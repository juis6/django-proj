from background_task import background
from django.utils import timezone
from .models import Task
import time

PROGRESS_UPDATES = 300
CANCELLATION_CHECKS = 100


@background(schedule=0)
def calculate_fibonacci_task(task_id, n):
    try:
        task = Task.objects.get(id=task_id)

        task.status = "in_progress"
        task.progress = 0
        task.save()

        if n == 0:
            result = "0"
        elif n == 1:
            result = "1"
        else:
            a, b = 0, 1

            progress_interval = max(1, n // PROGRESS_UPDATES)
            cancel_check_interval = max(1, n // CANCELLATION_CHECKS)

            for i in range(2, n + 1):
                a, b = b, a + b
                time.sleep(0.001)

                if i % progress_interval == 0:
                    progress = int((i / n) * 100)
                    task.refresh_from_db()

                    if task.status == "cancelled":
                        task.progress = progress
                        task.completed_at = timezone.now()
                        task.save()
                        print(f"\nTASK #{task_id} CANCELLED at {progress}%")
                        return

                    task.progress = min(progress, 99)
                    task.save(update_fields=["progress"])

                    print(f"\nTASK #{task_id} PROGRESS: {task.progress}%")

                if i % cancel_check_interval == 0:
                    task.refresh_from_db()

                    if task.status == "cancelled":
                        progress = int((i / n) * 100)
                        task.progress = progress
                        task.completed_at = timezone.now()
                        task.save()
                        print(f"\nTASK #{task_id} CANCELLED at {progress}%")
                        return

            result = str(b)

            if len(result) > 10:
                result = f"{result[0]}.{result[1:10]}E+{len(result)-1}"

        task.refresh_from_db()

        if task.status != "cancelled":
            task.result = result
            task.status = "completed"
            task.progress = 100
            task.completed_at = timezone.now()
            task.save()

            print(f"\nTASK #{task_id} COMPLETED")
        else:
            task.completed_at = timezone.now()
            task.save()

            print(f"\nTASK #{task_id} WAS CANCELLED BEFORE COMPLETION")

    except Task.DoesNotExist:
        print(f"Task with id {task_id} does not exist.")

    except Exception as e:
        print(f"An error occurred while processing task #{task_id}: {str(e)}")

        task = Task.objects.get(id=task_id)
        task.status = "failed"
        task.completed_at = timezone.now()
        task.save()
