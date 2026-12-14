import json
import os
import threading
from datetime import datetime, timedelta

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.colorpicker import ColorPicker
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput

try:
    from jnius import autoclass
    from android.permissions import request_permissions, Permission
    ANDROID = True
except ImportError:
    ANDROID = False

try:
    from plyer import tts, stt, notification
    PLYER = True
except ImportError:
    PLYER = False

REMINDERS_FILE = "reminders.json"

def load_reminders():
    if os.path.exists(REMINDERS_FILE):
        with open(REMINDERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_reminders(reminders):
    with open(REMINDERS_FILE, "w", encoding="utf-8") as f:
        json.dump(reminders, f, ensure_ascii=False, indent=2)

def open_app(package_name):
    if not ANDROID:
        print(f"[PC] Открыл бы приложение: {package_name}")
        return False
    try:
        Intent = autoclass('android.content.Intent')
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        activity = PythonActivity.mActivity
        pm = activity.getPackageManager()
        intent = pm.getLaunchIntentForPackage(package_name)
        if intent:
            activity.startActivity(intent)
            return True
    except Exception as e:
        print("Ошибка открытия приложения:", e)
    return False

class JarvisRoot(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", padding=20, spacing=10, **kwargs)
        self.bg_color = (0.05, 0.1, 0.2, 0.85)
        Window.clearcolor = self.bg_color

        self.add_widget(Label(
            text="[b]J.A.R.V.I.S.[/b]",
            markup=True,
            font_size="28sp",
            size_hint_y=0.15
        ))

        self.status_label = Label(
            text="Готов к работе. Нажмите «Слушать».",
            font_size="16sp",
            size_hint_y=0.15
        )
        self.add_widget(self.status_label)

        self.listen_btn = Button(
            text="🎤 Слушать",
            font_size="20sp",
            size_hint_y=0.2
        )
        self.listen_btn.bind(on_press=self.start_listening)
        self.add_widget(self.listen_btn)

        self.manual_input = TextInput(
            hint_text="Или введите команду вручную...",
            multiline=False,
            size_hint_y=0.15
        )
        self.manual_input.bind(on_text_validate=self.handle_manual_command)
        self.add_widget(self.manual_input)

        settings_btn = Button(text="⚙️ Настройки окна", size_hint_y=0.1)
        settings_btn.bind(on_press=self.open_settings)
        self.add_widget(settings_btn)

        rem_btn = Button(text="📋 Мои напоминания", size_hint_y=0.1)
        rem_btn.bind(on_press=self.show_reminders)
        self.add_widget(rem_btn)

        Clock.schedule_interval(self.check_reminders, 30)

    def open_settings(self, instance):
        content = BoxLayout(orientation="vertical", spacing=10, padding=10)
        color_picker = ColorPicker(size_hint_y=0.7)
        color_picker.color = Window.clearcolor[:3] + (1,)
        alpha_slider = Slider(min=0.1, max=1.0, value=Window.clearcolor[3], size_hint_y=0.1)

        def apply_settings(instance):
            r, g, b, _ = color_picker.color
            a = alpha_slider.value
            Window.clearcolor = (r, g, b, a)
            self.bg_color = (r, g, b, a)
            popup.dismiss()

        apply_btn = Button(text="Применить", size_hint_y=0.1)
        apply_btn.bind(on_press=apply_settings)

        content.add_widget(Label(text="Цвет фона и прозрачность", size_hint_y=0.1))
        content.add_widget(color_picker)
        content.add_widget(Label(text="Прозрачность (альфа)", size_hint_y=0.05))
        content.add_widget(alpha_slider)
        content.add_widget(apply_btn)

        popup = Popup(title="Настройки окна", content=content, size_hint=(0.9, 0.9))
        popup.open()

    def start_listening(self, instance):
        if not PLYER:
            self.status_label.text = "Plyer не установлен."
            return
        self.status_label.text = "Слушаю..."
        threading.Thread(target=self._listen_worker, daemon=True).start()

    def _listen_worker(self):
        try:
            stt.start()
            for _ in range(50):
                if stt.results:
                    text = stt.results[0]
                    stt.stop()
                    Clock.schedule_once(lambda dt: self.process_command(text))
                    return
                threading.Event().wait(0.1)
            stt.stop()
            Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', "Не расслышал."))
        except Exception as e:
            print("STT error:", e)
            Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', "Ошибка распознавания."))

    def handle_manual_command(self, instance):
        text = instance.text.strip()
        if text:
            instance.text = ""
            self.process_command(text)

    def process_command(self, text):
        text_lower = text.lower()
        self.status_label.text = f"Команда: «{text}»"
        self.speak(f"Выполняю: {text}")

        if "открой" in text_lower:
            if "youtube" in text_lower or "ютуб" in text_lower:
                open_app("com.google.android.youtube")
            elif "telegram" in text_lower or "телеграм" in text_lower:
                open_app("org.telegram.messenger")
            elif "камера" in text_lower or "camera" in text_lower:
                open_app("com.android.camera")
            else:
                self.speak("Не знаю такое приложение.")
            return

        if "напомни" in text_lower:
            self.create_reminder_from_text(text)
            return

        if "напоминания" in text_lower or "список" in text_lower:
            self.show_reminders(None)
            return

    def speak(self, text):
        if PLYER:
            try:
                tts.speak(text)
            except Exception as e:
                print("TTS error:", e)
        print("[JARVIS]:", text)

    def create_reminder_from_text(self, text):
        import re
        now = datetime.now()
        match = re.search(r"через\s+(\d+)\s*(минут|час)", text.lower())
        if match:
            amount = int(match.group(1))
            unit = match.group(2)
            delta = timedelta(minutes=amount) if "минут" in unit else timedelta(hours=amount)
            remind_time = now + delta
            message = re.sub(r"напомни\s+через\s+\d+\s*(минут|час)\s*", "", text, flags=re.IGNORECASE).strip()
            if not message:
                message = "Без описания"
            reminders = load_reminders()
            reminders.append({"time": remind_time.isoformat(), "message": message})
            save_reminders(reminders)
            self.speak(f"Напомню через {amount} {unit}: {message}")
        else:
            self.speak("Скажите, например: «Напомни через 10 минут позвонить».")

    def check_reminders(self, dt):
        reminders = load_reminders()
        now = datetime.now()
        still_active = []
        changed = False
        for rem in reminders:
            try:
                rem_time = datetime.fromisoformat(rem["time"])
            except Exception:
                continue
            if rem_time <= now:
                msg = rem["message"]
                if PLYER:
                    try:
                        notification.notify(title="J.A.R.V.I.S.", message=msg, timeout=10)
                    except Exception:
                        pass
                self.speak(f"Напоминание: {msg}")
                changed = True
            else:
                still_active.append(rem)
        if changed:
            save_reminders(still_active)

    def show_reminders(self, instance):
        reminders = load_reminders()
        if not reminders:
            text = "Напоминаний нет."
        else:
            lines = []
            for r in reminders:
                try:
                    t = datetime.fromisoformat(r["time"]).strftime("%d.%m %H:%M")
                except Exception:
                    t = r["time"]
                lines.append(f"{t} — {r['message']}")
            text = "\n".join(lines)

        popup = Popup(
            title="Напоминания",
            content=Label(text=text, font_size="14sp"),
            size_hint=(0.9, 0.6)
        )
        popup.open()

class JarvisApp(App):
    def build(self):
        if ANDROID:
            request_permissions([Permission.RECORD_AUDIO, Permission.POST_NOTIFICATIONS])
        return JarvisRoot()

if __name__ == "__main__":
    JarvisApp().run()
