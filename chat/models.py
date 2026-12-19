# SPDX-License-Identifier: MIT
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class User(AbstractUser):
    """The account model. It exists before the first migration, so it can gain fields later."""

    class Meta(AbstractUser.Meta):
        constraints = [
            # One account per address, whatever its case: logins by email must find exactly one.
            models.UniqueConstraint(
                Lower("email"), condition=~models.Q(email=""), name="user_email_unique"
            ),
        ]


class Message(models.Model):
    """A chat message in a room or a direct conversation, named by its topic."""

    topic = models.CharField(max_length=100)
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name="messages")
    text = models.CharField(max_length=500)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["topic", "-id"], name="message_topic_newest")]

    def __str__(self) -> str:
        return f"{self.author}: {self.text[:50]}"
