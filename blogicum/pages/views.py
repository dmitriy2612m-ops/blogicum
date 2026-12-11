from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.generic import TemplateView


class AboutView(TemplateView):
    """Страница «О проекте»."""

    template_name = 'pages/about.html'


class RulesView(TemplateView):
    """Страница «Наши правила»."""

    template_name = 'pages/rules.html'


def csrf_failure(request: HttpRequest, reason: str = '') -> HttpResponse:
    """Показать страницу ошибки CSRF-токена."""
    return render(request, 'pages/403csrf.html', status=403)


def page_not_found(request: HttpRequest, exception=None) -> HttpResponse:
    """Показать страницу с ошибкой 404."""
    return render(request, 'pages/404.html', status=404)


def server_error(request: HttpRequest) -> HttpResponse:
    """Показать страницу с ошибкой 500."""
    return render(request, 'pages/500.html', status=500)
