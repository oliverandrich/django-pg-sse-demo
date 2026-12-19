# SPDX-License-Identifier: MIT
from django import forms

from chat.models import Message


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ["text"]
        widgets = {
            "text": forms.TextInput(
                attrs={
                    # daisyUI's focus outline sits 2px off the field and runs under the button.
                    # The border in the button's colour marks the focus instead.
                    "class": (
                        "input join-item w-full focus-within:outline-none"
                        " focus-within:[--input-color:var(--color-primary)]"
                    ),
                    "placeholder": "Write a message…",
                    "autocomplete": "off",
                    "autofocus": True,
                }
            )
        }
