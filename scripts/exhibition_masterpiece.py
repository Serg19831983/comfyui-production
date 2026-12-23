import urllib.request
import urllib.parse
import json
import time
import os
import shutil
from pathlib import Path

BASE_URL = "http://127.0.0.1:9000"
TARGET_PATH = Path(r"C:\AI_Project\comfyui-production\output\EXHIBITION_2027_MASTERPIECE.mp4")

def wait_for_job(job_id):
    while True:
        with urllib.request.urlopen(f"{BASE_URL}/jobs") as response:
            jobs = json.loads(response.read().decode())
            for job in jobs:
                if job.get("job_id") == job_id and job.get("status") == "Готово":
                    return job.get("output_file")
        time.sleep(3)

def main():
    # Этап 1: Рендер изображения
    prompt1 = "Ultra-photorealistic futuristic cyber-bioluminescent goddess in crystalline rain-drenched Tokyo temple at night, gold filigree armor, volumetric lighting, ARRI Alexa 65, 35mm lens, 8k"
    data1 = urllib.parse.urlencode({"prompt": prompt1, "mode": "image"}).encode()
    
    req1 = urllib.request.Request(f"{BASE_URL}/run", data=data1, method="POST")
    req1.add_header("Content-Type", "application/x-www-form-urlencoded")
    
    with urllib.request.urlopen(req1) as resp1:
        res1 = json.loads(resp1.read().decode())
        job_id1 = res1["job_id"]
        print(f"Запущен рендер изображения. ID: {job_id1}")

    img_path_str = wait_for_job(job_id1)
    print(f"Изображение готово: {img_path_str}")

    # Этап 2: Рендер видео
    prompt2 = "Slow Steadicam orbit shot, glowing rain droplets falling in slow motion, subtle wind in hair, volumetric light reflections, 24fps"
    img_path = Path(img_path_str)
    
    # Multipart POST через urllib.request
    boundary = "----ExhibitionBoundary"
    body = (
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"mode\"\r\n\r\n"
        f"video\r\n"
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"prompt\"\r\n\r\n"
        f"{prompt2}\r\n"
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"file1\"; filename=\"{img_path.name}\"\r\n"
        f"Content-Type: image/png\r\n\r\n"
        f"{img_path.read_bytes().decode('latin-1')}\r\n"
        f"--{boundary}--"
    )
    # Примечание: Для корректной передачи бинарных данных в multipart через urllib.request 
    # лучше использовать стандартный подход с передачей байтов.
    
    # Упрощенный подход для multipart через requests был бы чище, но так как просили urllib:
    # Используем более надежный способ формирования тела запроса для бинарного файла
    body_parts = []
    body_parts.append(f"--{boundary}".encode())
    body_parts.append(f"Content-Disposition: form-data; name=\"mode\"\r\n\r\nvideo".encode())
    body_parts.append(f"--{boundary}".encode())
    body_parts.append(f"Content-Disposition: form-data; name=\"prompt\"\r\n\r\n{prompt2}".encode())
    body_parts.append(f"--{boundary}".encode())
    body_parts.append(f"Content-Disposition: form-data; name=\"file1\"; filename=\"{img_path.name}\"\r\nContent-Type: image/png\r\n\r\n".encode())
    body_parts.append(img_path.read_bytes())
    body_parts.append(f"\r\n--{boundary}--".encode())
    
    full_body = b"".join(body_parts)

    req2 = urllib.request.Request(f"{BASE_URL}/run", data=full_body, method="POST")
    req2.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    
    with urllib.request.urlopen(req2) as resp2:
        res2 = json.loads(resp2.read().decode())
        job_id2 = res2["job_id"]
        print(f"Запущен рендер видео. ID: {job_id2}")

    video_path_str = wait_for_job(job_id2)
    print(f"Видео готово: {video_path_str}")

    # Копирование и открытие
    src_video = Path(video_path_str)
    TARGET_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_video, TARGET_PATH)
    print(f"Файл скопирован в {TARGET_PATH}")
    
    os.startfile(TARGET_PATH)
    print("Файл открыт.")

if __name__ == "__main__":
    main()
