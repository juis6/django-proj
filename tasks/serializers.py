from rest_framework import serializers
from django.contrib.auth.models import User
from .models import Task


class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(required=True, min_length=6, write_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "password"]
        read_only_fields = ["id"]

    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data["username"], password=validated_data["password"]
        )
        return user


class TaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = Task
        fields = [
            "id",
            "number",
            "result",
            "created_at",
            "status",
            "progress",
            "completed_at",
            "user",
            "server_url",
        ]
        read_only_fields = [
            "id",
            "result",
            "created_at",
            "user",
            "status",
            "progress",
            "completed_at",
            "server_url",
        ]

    def validate_number(self, value):
        if value < 0:
            raise serializers.ValidationError("Number must be a non-negative integer.")
        if value > 100000:
            raise serializers.ValidationError(
                "Number is too large. Please choose a number less than or equal to 100000."
            )
        return value
