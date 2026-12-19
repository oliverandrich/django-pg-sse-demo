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
                    "class": "input join-item w-full",
                    "placeholder": "Write a message…",
                    "autocomplete": "off",
                    "autofocus": True,
                }
            )
        }
