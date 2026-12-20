from django import forms


class LookupSelect(forms.Select):
    """Searchable select that loads matches from a remote JSON endpoint."""

    template_name = "partials/search_select.html"

    def __init__(self, attrs=None, lookup_url="", scope="", placeholder="Search by name…"):
        super().__init__(attrs)
        self.lookup_url = lookup_url
        self.scope = scope
        self.placeholder = placeholder
        self.include = ""
        self.selected_label = ""
        self.selected_name = ""
        self.selected_meta = ""
        self.selected_initials = ""

    def get_context(self, name, value, attrs):
        context = forms.Widget.get_context(self, name, value, attrs)
        widget = context["widget"]
        widget["lookup_url"] = self.lookup_url
        widget["scope"] = self.scope
        widget["include"] = self.include
        widget["placeholder"] = self.placeholder
        widget["selected_label"] = self.selected_label
        widget["selected_name"] = self.selected_name
        widget["selected_meta"] = self.selected_meta
        widget["selected_initials"] = self.selected_initials
        widget["value"] = value or ""
        return context


class FileUploadInput(forms.ClearableFileInput):
    """Drag-and-drop upload with a mobile camera shortcut."""

    template_name = "partials/file_upload.html"

    def __init__(self, attrs=None):
        base = {"accept": "image/*,application/pdf", "class": "upload-input"}
        if attrs:
            base.update(attrs)
        super().__init__(base)
        self.current_url = ""

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        widget = context["widget"]
        widget["type"] = self.input_type
        widget["current_url"] = self.current_url
        return context
