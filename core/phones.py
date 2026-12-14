from functools import lru_cache
import re

import phonenumbers as numbers
from babel import Locale
from django import forms
from django.utils.html import format_html


@lru_cache(maxsize=1)
def countries():
    names = Locale.parse("ar").territories
    short = {"SA": "السعودية", "AE": "الإمارات", "US": "أمريكا", "GB": "بريطانيا"}
    regions = sorted(numbers.SUPPORTED_REGIONS, key=lambda r: (r != "EG", names[r]))
    return tuple(
        (r, f"+{numbers.country_code_for_region(r)} \u200f{short.get(r, names[r])}")
        for r in regions
    )


def split_saved(value):
    if value:
        try:
            parsed = numbers.parse("+" + str(value).lstrip("+"))
            region = numbers.region_code_for_number(
                parsed
            ) or numbers.region_code_for_country_code(parsed.country_code)
            if region in numbers.SUPPORTED_REGIONS:
                national = numbers.format_number(
                    parsed, numbers.PhoneNumberFormat.NATIONAL
                )
                return region, numbers.normalize_digits_only(
                    national
                ) or numbers.national_significant_number(parsed)
        except numbers.NumberParseException:
            pass
    return "EG", value or ""


class PhoneWidget(forms.TextInput):
    input_type = "tel"

    def __init__(self, region, saved):
        super().__init__(
            attrs={
                "dir": "ltr",
                "autocomplete": "tel-national",
                "inputmode": "tel",
                "placeholder": "رقم الموبايل",
                "maxlength": 32,
            }
        )
        self.region = region
        self.saved = saved

    def render(self, name, value, attrs=None, renderer=None):
        region, local = (
            split_saved(value) if self.region is None else (self.region, value)
        )
        select = forms.Select(
            choices=countries(),
            attrs={
                "aria-label": "الدولة ومفتاح الاتصال",
                "dir": "ltr",
                "id": (attrs or {}).get("id", name) + "_region",
            },
        )
        return format_html(
            '<span class="phonePair" dir="ltr">{}{}</span>',
            select.render(name + "_region", region, renderer=renderer),
            super().render(name, local, attrs, renderer),
        )


class PhoneField(forms.CharField):
    def __init__(self, *, region, saved, required):
        self.region = region
        self.saved = saved
        super().__init__(
            label="رقم واتساب",
            required=required,
            widget=PhoneWidget(region, saved),
            help_text="اختار الدولة واكتب رقمك المحلي. الرقم بيظهر للطرف التاني بعد قبول التعاون فقط.",
        )

    def to_python(self, value):
        raw = super().to_python(value)
        if not raw:
            return ""
        digits = raw.translate(
            str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
        )
        digits = re.sub(r"[\s().\-\u200e\u200f]", "", digits)
        if self.region is None:
            # Older forms post a complete international number without a selector.
            if len(digits) == 11 and digits.startswith(("010", "011", "012", "015")):
                digits = "2" + digits
            return digits.removeprefix("+")
        if self.region not in numbers.SUPPORTED_REGIONS or not re.fullmatch(
            r"\+?[0-9]{1,20}", digits
        ):
            raise forms.ValidationError("اختار الدولة واكتب رقم الموبايل بالأرقام.")
        if self.saved and (self.region, digits) == split_saved(self.saved):
            return self.saved
        try:
            if digits.startswith("00"):
                digits = "+" + digits[2:]
            parsed = numbers.parse(digits, self.region)
            if parsed.country_code != numbers.country_code_for_region(self.region):
                raise forms.ValidationError(
                    "مفتاح الرقم مختلف عن الدولة المختارة. راجع الاختيار."
                )
            if numbers.is_possible_number(parsed):
                return numbers.format_number(parsed, numbers.PhoneNumberFormat.E164)[1:]
        except numbers.NumberParseException:
            pass
        raise forms.ValidationError("راجع عدد أرقام الموبايل ومفتاح الدولة.")
