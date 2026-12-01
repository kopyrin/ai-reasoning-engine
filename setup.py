#!/usr/bin/env python3
"""
setup.py — автоустановка AI Reasoning Engine.
Заменяет start.bat и start.sh. Один файл для всех платформ.
"""

import os
import sys
import time
import shutil
import subprocess
import webbrowser
import json
from pathlib import Path

ROOT = Path(__file__).parent.resolve()

def port_is_free(port, host="127.0.0.1"):
    """Проверяет, свободен ли порт. True — свободен, False — занят."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) != 0

def create_dir(path):
    path.mkdir(parents=True, exist_ok=True)
    print(f"  [+] Создана папка: {path.relative_to(ROOT)}")

def create_file(path, content):
    path.write_text(content, encoding="utf-8")
    print(f"  [+] Создан файл: {path.relative_to(ROOT)}")

def run(cmd, check=False, capture=False):
    """Запускает команду и возвращает результат."""
    try:
        result = subprocess.run(
            cmd, shell=True,
            capture_output=capture,
            text=True,
            timeout=300
        )
        if check and result.returncode != 0:
            return False
        return result.returncode == 0
    except Exception:
        return False


def check_port(url, timeout=2):
    """Проверяет, доступен ли URL."""
    try:
        import urllib.request
        urllib.request.urlopen(url, timeout=timeout)
        return True
    except Exception:
        return False


def main():
    print()
    print("=" * 50)
    print("  AI REASONING ENGINE - АВТОУСТАНОВКА")
    print("=" * 50)
    print()

    # [5/12] Docker
    print("[1/9] Проверяю Docker Desktop...")
    if not run("docker ps", capture=True):
        print("  [!] Docker не запущен. Открываю Docker Desktop...")
        if sys.platform == "win32":
            os.startfile("C:\\Program Files\\Docker\\Docker Desktop.exe")
        elif sys.platform == "darwin":
            run("open -a Docker")
        else:
            print("  [!] Запустите Docker Desktop вручную.")
            sys.exit(1)

        print("  [~] Жду запуска Docker...")
        for i in range(60):
            time.sleep(5)
            if run("docker ps", capture=True):
                break
            print(f"  [~] Жду... ({(i + 1) * 5} сек)")
        else:
            print("  [!] Docker не запустился за 5 минут.")
            sys.exit(1)
    print("  [+] Docker готов.")

    # [6/12] Python (мы уже в Python, но проверим версию)
    print()
    print("[2/9] Проверяю Python...")
    print(f"  [+] Python {sys.version.split()[0]}")

    # [3/9] .env
    print()
    print("[3/9] Настраиваю окружение...")
    env_file = ROOT / ".env"
    if not env_file.exists():
        example = ROOT / ".env.example"
        if example.exists():
            shutil.copy(example, env_file)
            print("  [+] Создан .env из шаблона.")
            print("  [!] Отредактируйте .env и укажите LLM-провайдер:")
            print("      OLLAMA_MODEL=qwen2.5:7b")
            print("      или OPENROUTER_API_KEY=ваш_ключ")
        else:
            print("  [!] .env.example не найден!")
            sys.exit(1)
    else:
        print("  [+] .env уже существует.")

    # [7/12] Python-зависимости
    print()
    print("[4/9] Проверяю Python-зависимости AI-сервера...")
    try:
        import fastapi
        print("  [+] Зависимости уже установлены.")
    except ImportError:
        print("  [~] Устанавливаю requirements.txt (1-2 минуты)...")
        req = ROOT / "requirements.txt"
        if req.exists():
            if not run(f"{sys.executable} -m pip install -r {req}"):
                print("  [!] Ошибка установки зависимостей.")
                sys.exit(1)
            print("  [+] Зависимости установлены.")
        else:
            print("  [!] requirements.txt не найден.")

    # [8/12] Ollama
    print()
    print("[8/12] Проверяю Ollama...")
    ollama_path = shutil.which("ollama")

    if not ollama_path and sys.platform == "win32":
        possible_paths = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
            Path("C:/Program Files/Ollama/ollama.exe"),
            Path("C:/Program Files (x86)/Ollama/ollama.exe"),
        ]
        for p in possible_paths:
            if p.exists():
                ollama_path = str(p)
                break

    if not ollama_path:
        print("  [!] Ollama не найден. Не критично — можно использовать")
        print("      облачные провайдеры (OpenRouter, Groq, Cloudflare).")
        print("      Установка: https://ollama.com/download")
    else:
        # Жесткая проверка: запускаем, если не отвечает
        if not check_port("http://localhost:11434/api/tags"):
            print("  [~] Ollama не отвечает. Запускаю в фоне...")
            try:
                if sys.platform == "win32":
                    # Запускаем через путь, который нашли
                    subprocess.Popen(
                        [ollama_path, "serve"],
                        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                else:
                    subprocess.Popen(
                        [ollama_path, "serve"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                
                # Ждем, пока Ollama поднимется (до 30 секунд)
                print("  [~] Жду запуска Ollama (до 30 сек)...")
                ollama_ready = False
                for i in range(6):
                    time.sleep(5)
                    if check_port("http://localhost:11434/api/tags"):
                        print("  [+] Ollama запущена и отвечает.")
                        ollama_ready = True
                        break
                    print(f"  [~] Жду Ollama... ({(i + 1) * 5}/30 сек)")
                
                if not ollama_ready:
                    print("  [!] Ollama не запустилась за 30 сек.")
                    print("  [!] Попробуйте запустить 'ollama serve' вручную в отдельном окне.")
                    print("  [~] Нажмите Enter, чтобы продолжить (возможно, вы используете облачную модель)...")
                    input()
            except Exception as e:
                print(f"  [!] Не удалось запустить Ollama автоматически: {e}")
                print("      Запустите Ollama вручную и нажмите Enter...")
                input()
        else:
            print("  [+] Ollama уже работает.")

    # [9/12] Docker stack
    print()
    print("[6/9] Запускаю n8n и Crawl4AI в Docker...")

    # 1. Загружаем .env в текущее окружение Python (без сторонних библиотек)
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ[k.strip()] = v.strip()

    # 2. Убиваем старые контейнеры (на случай если остались от прошлых запусков)
    print("  [~] Очищаю старые контейнеры...")
    run("docker rm -f alles_n8n alles_crawl4ai", capture=True)

    # 3. Останавливаем текущий проект
    run("docker compose down", capture=True)

    # 4. Запускаем заново
    if not run("docker compose up -d"):
        print("  [!] Ошибка запуска docker compose.")
        print("  [!] Попробуйте выполнить вручную: docker rm -f alles_n8n alles_crawl4ai && docker compose up -d")
        sys.exit(1)
    print("  [+] Контейнеры запущены.")

    # [10/12] Ожидание n8n
    print()
    print("[7/9] Жду готовности n8n...")
    for i in range(24):
        time.sleep(5)
        if check_port("http://localhost:5678/healthz"):
            print("  [+] n8n готов.")
            break
        print(f"  [~] n8n запускается... ({(i + 1) * 5}/120 сек)")
    else:
        print("  [!] n8n не запустился за 2 минуты.")
        print("  [!] Проверьте: docker compose logs n8n")
        sys.exit(1)

    # [11/12] ЗАПУСК AI-СЕРВЕРА
    print()
    print("[8/9] Запускаю AI-сервер локально (порт 8000)...")
    ai_dir = ROOT / "core" / "ai_server"
    
    if not (ai_dir / "ai_server.py").exists():
        print("  [!] ai_server.py не найден в core/ai_server/")
        sys.exit(1)

    if sys.platform == "win32":
        subprocess.Popen(
            [sys.executable, "ai_server.py"],
            cwd=ai_dir,
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
    else:
        subprocess.Popen(
            [sys.executable, "ai_server.py"],
            cwd=ai_dir
        )
        
    print("  [~] Жду готовности AI-сервера и сборки пула моделей (до 60 сек)...")
    
    import json
    import urllib.request
    
    ai_ready = False
    for i in range(12): # 12 раз по 5 секунд = 60 секунд
        time.sleep(5)
        try:
            req = urllib.request.urlopen("http://localhost:8000/health", timeout=2)
            data = json.loads(req.read().decode())
            
            if data.get("status") == "ok" and data.get("models_count", 0) > 0:
                print(f"  [+] AI-сервер готов! Доступно моделей: {data['models_count']} ({', '.join(data['models'])})")
                ai_ready = True
                break
            elif data.get("status") == "error":
                print(f"  [~] Жду модели... ({(i + 1) * 5}/60 сек)")
                
        except Exception:
            pass # Сервер еще запускается
            
    if not ai_ready:
        print()
        print("  [!] ОШИБКА: AI-сервер запустился, но НЕ НАШЕЛ НИ ОДНОЙ РАБОЧЕЙ МОДЕЛИ.")
        print("  [!] Без модели движок не сможет генерировать текст.")
        print("  [!] Проверьте:")
        print("      1. Запущена ли Ollama? (http://localhost:11434)")
        print("      2. Скачана ли модель? Выполните: ollama run qwen2.5:7b")
        print("      3. Или добавьте ключ облачного провайдера в .env (например, OPENROUTER_API_KEY)")
        print()
        print("  [~] Установка прервана. Нажмите Enter для выхода...")
        input()
        sys.exit(1)

    # [12/12] ПРОВЕРКА ПРОЕКТОВ (не создаём, если уже есть)
    print()
    print("[9/9] Проверяю проекты...")

    projects_dir = ROOT / "projects"
    if not projects_dir.is_dir():
        print(f"  [!] Каталог {projects_dir} не найден. Создайте его и положите туда проекты.")
        sys.exit(1)

    found = []
    for proj in sorted(projects_dir.iterdir()):
        if not proj.is_dir():
            continue
        pj = proj / "project.json"
        if pj.exists():
            found.append(proj.name)
        else:
            print(f"  [!] {proj.name}: нет project.json — пропуск")

    if not found:
        print("  [!] Не найдено ни одного проекта с project.json.")
        sys.exit(1)

    print(f"  [+] Найдено проектов: {len(found)}")
    for name in found:
        print(f"      - {name}")

    # Проверяем, что в активном проекте есть input/
    active = os.getenv("ACTIVE_PROJECT", "marketing")
    active_dir = projects_dir / active
    if not active_dir.is_dir():
        print(f"  [!] Активный проект '{active}' не найден в projects/.")
        print(f"      Укажите ACTIVE_PROJECT в .env одним из: {', '.join(found)}")
        sys.exit(1)

    input_dir = active_dir / "input"
    if not input_dir.is_dir() or not any(input_dir.glob("*.txt")):
        print(f"  [!] В {active}/input/ нет *.txt — workflow нечего выполнять.")
        sys.exit(1)

    print(f"  [+] Активный проект: {active}")

    webbrowser.open("http://localhost:5678")


    print()
    print("=" * 50)
    print("  УСТАНОВКА ЗАВЕРШЕНА!")
    print("=" * 50)
    print()
    print("  n8n:         http://localhost:5678")
    print("  Логин:       admin")
    print("  Пароль:      admin")
    print("  AI-сервер:   http://localhost:8000")
    print("  Ollama:      http://localhost:11434")
    print()
    print("  СЛЕДУЮЩИЙ ШАГ:")
    print("  1. В n8n нажмите '+' (создать workflow)")
    print("  2. Перетащите файл core/n8n/master_workflow.json в окно")
    print("  3. Нажмите 'Execute Workflow'")
    print()
    print("  Документация: docs/SCENARIO_GUIDE.md")
    print("=" * 50)
    print()
    input("Нажмите Enter для выхода...")


if __name__ == "__main__":
    if "--check" in sys.argv:
        print("Режим проверки: ничего не запускаю.\n")
        print(f"  Python: {sys.version.split()[0]}")
        print(f"  Docker: {'OK' if run('docker ps', capture=True) else 'НЕ ЗАПУЩЕН'}")
        print(f"  Ollama: {'OK' if shutil.which('ollama') else 'НЕ НАЙДЕН (опционально)'}")
        print(f"  Порт 5678: {'свободен' if port_is_free(5678) else 'ЗАНЯТ'}")
        print(f"  Порт 8000: {'свободен' if port_is_free(8000) else 'ЗАНЯТ'}")
        sys.exit(0)

    # Проверка: если стек уже запущен и не передан флаг --restart
    if "--restart" not in sys.argv and not port_is_free(5678) and not port_is_free(8000):
        print("Стек уже запущен. Используйте --restart, чтобы перезапустить.")
        webbrowser.open("http://localhost:5678")
        sys.exit(0)

    main()