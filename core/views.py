from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def login(request):
    return render(request, "core/login.html")


@require_GET
def signup(request):
    return render(request, "core/signup.html")


@require_GET
def profile(request):
    return render(request, "core/profile.html", {"demo_user": True})
