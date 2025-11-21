from django.conf import settings
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth.models import User
from .models import Task
from .serializers import TaskSerializer, UserRegistrationSerializer
from .tasks import calculate_fibonacci_task


class UserRegistrationViewSet(viewsets.ModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = UserRegistrationSerializer

    @action(detail=False, methods=["post"])
    def register(self, request):
        serializer = self.get_serializer(data=request.data)

        if serializer.is_valid():
            user = serializer.save()

            return Response(
                {"id": user.id, "username": user.username},
                status=status.HTTP_201_CREATED,
            )

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class TaskViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = TaskSerializer

    # GET /api/tasks/
    def list(self, request):
        tasks = Task.objects.filter(user=request.user)
        serializer = self.get_serializer(tasks, many=True)

        return Response(serializer.data)

    # POST /api/tasks/
    def create(self, request):
        serializer = self.get_serializer(data=request.data)

        if serializer.is_valid():
            server_port = request.META.get("SERVER_PORT", "8000")
            server_url = f"http://127.0.0.1:{server_port}"

            task = Task.objects.create(
                user=request.user,
                number=serializer.validated_data["number"],
                server_url=server_url,
            )

            calculate_fibonacci_task(task.id, task.number)

            return Response(
                self.get_serializer(task).data, status=status.HTTP_201_CREATED
            )

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    # GET /api/tasks/{pk}/
    def retrieve(self, request, pk=None):
        try:
            task = Task.objects.get(pk=pk, user=request.user)
            serializer = self.get_serializer(task)

            return Response(serializer.data)
        except Task.DoesNotExist:
            return Response(
                {"error": "Task not found."}, status=status.HTTP_404_NOT_FOUND
            )

    # POST /api/tasks/{pk}/cancel/
    @action(detail=True, methods=["put"])
    def cancel(self, request, pk=None):
        try:
            task = Task.objects.get(pk=pk, user=request.user)

            if task.status != "in_progress":
                return Response(
                    {"error": "Only tasks that are in progress can be cancelled."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            task.status = "cancelled"
            task.save(update_fields=["status"])

            print(f"\nTASK #{task.id} SET TO CANCELLED")

            return Response(self.get_serializer(task).data)
        except Task.DoesNotExist:
            return Response(
                {"error": "Task not found."}, status=status.HTTP_404_NOT_FOUND
            )

    # GET /api/tasks/{pk}/progress/
    @action(detail=True, methods=["get"])
    def progress(self, request, pk=None):
        try:
            task = Task.objects.get(pk=pk, user=request.user)

            return Response(
                {"id": task.id, "progress": task.progress, "status": task.status}
            )
        except Task.DoesNotExist:
            return Response(
                {"error": "Task not found."}, status=status.HTTP_404_NOT_FOUND
            )


@api_view(["GET"])
@permission_classes([AllowAny])
def server_status(request):
    server_port = request.META.get("SERVER_PORT", "8000")
    server_url = f"http://127.0.0.1:{server_port}"

    in_progress_tasks = Task.objects.filter(
        status="in_progress", server_url=server_url
    ).count()

    max_tasks_per_server = getattr(settings, "MAX_TASKS_PER_SERVER")

    available_slots = max_tasks_per_server - in_progress_tasks
    busy = in_progress_tasks >= max_tasks_per_server

    return Response(
        {
            "busy": busy,
            "in_progress_tasks": in_progress_tasks,
            "available_slots": max(0, available_slots),
            "server_url": server_url,
            "max_tasks_per_server": max_tasks_per_server,
        }
    )
