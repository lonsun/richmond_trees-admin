from datetime import date, datetime

from django import template
from django.urls import reverse
from django.utils.html import format_html
from django.utils.timezone import localtime

register = template.Library()


@register.filter
def show(value):
    """Yes/No, ISO dates, Pacific times, and nothing at all for missing values."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        return localtime(value).strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    return value


@register.simple_tag
def row(label, value):
    """One labelled value on a details page."""
    return format_html(
        '<div class="row edit-row"><div class="col-xs-4 col-md-2 text-right">'
        '<strong>{}</strong></div><div class="col-xs-8 col-md-4">{}</div></div>',
        label,
        show(value),
    )


@register.simple_tag(takes_context=True)
def nav_link(context, url_name, label, prefix):
    active = context["request"].path.startswith(prefix)
    return format_html(
        '<li class="{}"><a href="{}">{}</a></li>',
        "active" if active else "",
        reverse(url_name),
        label,
    )
