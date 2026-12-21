from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("switch-parish/", views.switch_parish, name="switch_parish"),
    path("login/", views.SignInView.as_view(), name="login"),
    path("logout/", views.SignOutView.as_view(), name="logout"),
    path("password/forgot/", views.ForgotPasswordView.as_view(), name="password_forgot"),
    path(
        "password/forgot/sent/",
        auth_views.PasswordResetDoneView.as_view(template_name="auth/forgot_sent.html"),
        name="password_reset_sent",
    ),
    path("password/reset/<uidb64>/<token>/", views.ResetConfirmView.as_view(), name="password_reset_confirm"),
    path(
        "password/reset/done/",
        auth_views.PasswordResetCompleteView.as_view(template_name="auth/reset_done.html"),
        name="password_reset_complete",
    ),
    path("password/change/", views.ChangePasswordView.as_view(), name="password_change"),
    path("account/", views.profile, name="profile"),
    path("users/", views.user_list, name="user_list"),
    path("users/new/", views.user_create, name="user_create"),
    path("users/roles/", views.role_list, name="role_list"),
    path("users/roles/new/", views.role_create, name="role_create"),
    path("users/roles/<uuid:pk>/edit/", views.role_edit, name="role_edit"),
    path("users/roles/<uuid:pk>/delete/", views.role_delete, name="role_delete"),
    path("users/<uuid:pk>/", views.user_detail, name="user_detail"),
    path("users/<uuid:pk>/edit/", views.user_edit, name="user_edit"),
    path("users/<uuid:pk>/toggle-active/", views.user_toggle_active, name="user_toggle_active"),
    path("users/<uuid:pk>/reset-password/", views.user_reset_password, name="user_reset_password"),
    path("users/<uuid:pk>/delete/", views.user_delete, name="user_delete"),
    path("activity/", views.log_list, name="log_list"),
]
