import json

from django import forms


GOVERNORATES = {
    "القاهرة": "Cairo",
    "الجيزة": "Giza",
    "الإسكندرية": "Alexandria|Eskendereya",
    "أسوان": "Aswan",
    "أسيوط": "Asyut|Assiut",
    "الأقصر": "Luxor",
    "الإسماعيلية": "Ismailia",
    "البحر الأحمر": "Red Sea",
    "البحيرة": "Beheira|Behera",
    "الدقهلية": "Dakahlia",
    "السويس": "Suez",
    "الشرقية": "Sharqia|Sharkia",
    "الغربية": "Gharbia",
    "الفيوم": "Fayoum|Faiyum",
    "القليوبية": "Qalyubia|Qalyubiyya|Kalyoubia",
    "المنوفية": "Monufia|Menofia",
    "المنيا": "Minya|Menia",
    "الوادي الجديد": "New Valley",
    "بني سويف": "Beni Suef|Bani Sweif",
    "بورسعيد": "Port Said",
    "جنوب سيناء": "South Sinai",
    "دمياط": "Damietta",
    "سوهاج": "Sohag",
    "شمال سيناء": "North Sinai",
    "قنا": "Qena|Kena",
    "كفر الشيخ": "Kafr El Sheikh|Kafr Elsheikh",
    "مطروح": "Matrouh|Matruh|مرسى مطروح",
}


class GovernorateField(forms.ChoiceField):
    def __init__(self, saved="", empty="اختاري المحافظة"):
        choices = [("", empty), *((name, name) for name in GOVERNORATES)]
        if saved and saved not in GOVERNORATES:
            choices.append((saved, saved + " (القيمة المحفوظة)"))
        super().__init__(
            label="المحافظة",
            required=False,
            choices=choices,
            widget=forms.Select(
                attrs={
                    "aria-label": "المحافظة",
                    "data-governorates": json.dumps(GOVERNORATES, ensure_ascii=False),
                }
            ),
            error_messages={"invalid_choice": "اختاري محافظة من القائمة."},
        )

    def to_python(self, value):
        value = super().to_python(value)
        if value and not self.valid_value(value):
            for name, aliases in GOVERNORATES.items():
                if value.casefold() in aliases.casefold().split("|"):
                    return name
        return value


class GovernorateFilter(forms.Form):
    city = GovernorateField(empty="كل المحافظات")
