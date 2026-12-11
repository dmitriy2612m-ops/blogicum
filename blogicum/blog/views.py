from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Count, QuerySet
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.timezone import now
from django.views.generic import CreateView, DeleteView, UpdateView

from core.constants import POSTS_BY_PAGE

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post, User


def published_posts() -> QuerySet:
    """Вернуть публикации, доступные всем посетителям сайта."""
    return Post.objects.select_related(
        'author', 'category', 'location'
    ).filter(
        is_published=True,
        pub_date__lte=now(),
        category__is_published=True,
    )


def paginate(request: HttpRequest, posts: QuerySet):
    """Разбить публикации на страницы и вернуть текущую страницу."""
    paginator = Paginator(posts, POSTS_BY_PAGE)
    return paginator.get_page(request.GET.get('page'))


def index(request: HttpRequest) -> HttpResponse:
    """Показать ленту публикаций."""
    post_list = published_posts().annotate(
        comment_count=Count('comments')
    ).order_by('-pub_date')
    context = {'page_obj': paginate(request, post_list)}
    return render(request, 'blog/index.html', context)


def post_detail(request: HttpRequest, post_id: int) -> HttpResponse:
    """Показать отдельную публикацию и комментарии к ней."""
    post = get_object_or_404(
        Post.objects.select_related('author', 'category', 'location'),
        id=post_id,
    )
    is_author = request.user == post.author
    is_visible = (
        post.is_published
        and post.pub_date <= now()
        and post.category is not None
        and post.category.is_published
    )
    if not is_author and not is_visible:
        raise Http404('Публикация не найдена')
    context = {
        'post': post,
        'form': CommentForm(),
        'comments': post.comments.select_related('author'),
    }
    return render(request, 'blog/detail.html', context)


def category_posts(
        request: HttpRequest, category_slug: str) -> HttpResponse:
    """Показать публикации выбранной категории."""
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True)
    post_list = published_posts().filter(category=category).annotate(
        comment_count=Count('comments')
    ).order_by('-pub_date')
    context = {
        'category': category,
        'page_obj': paginate(request, post_list),
    }
    return render(request, 'blog/category.html', context)


def profile(request: HttpRequest, username: str) -> HttpResponse:
    """Показать страницу пользователя и его публикации."""
    profile_user = get_object_or_404(User, username=username)
    post_list = Post.objects.filter(author=profile_user).select_related(
        'author', 'category', 'location'
    ).annotate(comment_count=Count('comments')).order_by('-pub_date')
    if request.user != profile_user:
        post_list = post_list.filter(
            is_published=True,
            pub_date__lte=now(),
            category__is_published=True,
        )
    context = {
        'profile': profile_user,
        'page_obj': paginate(request, post_list),
    }
    return render(request, 'blog/profile.html', context)


class PostCreateView(LoginRequiredMixin, CreateView):
    """Создать новую публикацию от имени текущего пользователя."""

    model = Post
    form_class = PostForm
    template_name = 'blog/create.html'

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            'blog:profile',
            kwargs={'username': self.request.user.username},
        )


class PostUpdateView(LoginRequiredMixin, UpdateView):
    """Отредактировать публикацию, если её автор — текущий пользователь."""

    model = Post
    form_class = PostForm
    template_name = 'blog/create.html'
    pk_url_kwarg = 'post_id'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        self.object = get_object_or_404(Post, id=kwargs['post_id'])
        if self.object.author != request.user:
            return redirect('blog:post_detail', post_id=self.object.id)
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        return reverse('blog:post_detail', kwargs={'post_id': self.object.id})


class PostDeleteView(LoginRequiredMixin, DeleteView):
    """Удалить публикацию после подтверждения."""

    model = Post
    template_name = 'blog/create.html'
    pk_url_kwarg = 'post_id'
    success_url = reverse_lazy('blog:index')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = PostForm(instance=self.object)
        return context

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        self.object = get_object_or_404(Post, id=kwargs['post_id'])
        if self.object.author != request.user:
            return redirect('blog:post_detail', post_id=self.object.id)
        return super().dispatch(request, *args, **kwargs)


@login_required
def add_comment(request: HttpRequest, post_id: int) -> HttpResponse:
    """Добавить комментарий к публикации."""
    post = get_object_or_404(Post, id=post_id)
    form = CommentForm(request.POST or None)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.user
        comment.save()
    return redirect('blog:post_detail', post_id=post.id)


@login_required
def edit_comment(
        request: HttpRequest, post_id: int, comment_id: int) -> HttpResponse:
    """Отредактировать собственный комментарий."""
    comment = get_object_or_404(
        Comment, id=comment_id, post_id=post_id)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    form = CommentForm(request.POST or None, instance=comment)
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    context = {'form': form, 'comment': comment}
    return render(request, 'blog/comment.html', context)


@login_required
def delete_comment(
        request: HttpRequest, post_id: int, comment_id: int) -> HttpResponse:
    """Удалить собственный комментарий после подтверждения."""
    comment = get_object_or_404(
        Comment, id=comment_id, post_id=post_id)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {'comment': comment})


@login_required
def edit_profile(request: HttpRequest) -> HttpResponse:
    """Отредактировать профиль текущего пользователя."""
    form = ProfileForm(request.POST or None, instance=request.user)
    if form.is_valid():
        form.save()
        return redirect(
            'blog:profile', username=request.user.username)
    return render(request, 'blog/user.html', {'form': form})


def registration(request: HttpRequest) -> HttpResponse:
    """Зарегистрировать нового пользователя."""
    form = UserCreationForm(request.POST or None)
    if form.is_valid():
        user = form.save()
        login(request, user)
        return redirect('blog:index')
    return render(
        request, 'registration/registration_form.html', {'form': form})
