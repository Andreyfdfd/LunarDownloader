import os, re, subprocess, tempfile, time, threading
from pathlib import Path
from urllib.parse import urlsplit
from PyQt6.QtCore import QLockFile

def make_job(url, destination, quality):
    u=urlsplit(url.strip())
    if u.scheme!='https' or u.netloc.lower() not in ('music.yandex.ru','music.yandex.com','music.yandex.kz','music.yandex.by') or not u.path.strip('/') or u.fragment:
        raise ValueError('Нужна прямая HTTPS-ссылка Яндекс Музыки')
    if quality not in ('aac','flac','mp3'): raise ValueError('Неверный формат')
    if not destination.strip() or not Path(destination).is_dir(): raise ValueError('Выберите существующую папку')
    return dict(kind='yandex_download',source=url.strip(),destination=str(Path(destination).resolve()),filename='Яндекс · '+u.path,quality=quality)

def download(job, stop, progress):
    job=make_job(job['source'],job['destination'],job['quality'])
    root=Path(__file__).resolve().parents[2]
    lock=QLockFile(str(root/'orbit-yandex.lock'))
    progress['value']=('Resolving','Ожидание backend Яндекс Музыки')
    while not lock.tryLock(100):
        if stop.is_set(): raise RuntimeError('Отменено')
    try:
        if stop.is_set(): raise RuntimeError('Отменено')
        with tempfile.TemporaryDirectory(prefix='lunar-yandex-') as tmp:
            cancel=Path(tmp)/'cancel'
            env={k:v for k,v in os.environ.items() if not k.startswith('YMDPLUS_GUI_')}
            env.update(YMDPLUS_GUI_MODE='1',YMDPLUS_GUI_ACTION='download',YMDPLUS_GUI_SOURCE_URL=job['source'],YMDPLUS_GUI_OUTPUT_DIR=job['destination'],YMDPLUS_GUI_QUALITY=job['quality'],YMDPLUS_GUI_CANCEL_FILE=str(cancel),YMDPLUS_GUI_ALLOW_YTDLP='0',YMDPLUS_GUI_AUTO_RETRY='1',YMDPLUS_GUI_AUTO_FAILOVER='1')
            progress['value']=('Downloading','Загрузка через существующий backend')
            with subprocess.Popen(['pwsh','-NoProfile','-NonInteractive','-File',str(root/'YandexMusicDownloader.ps1')],env=env,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW) as child:
                while child.poll() is None:
                    if stop.wait(.2):
                        cancel.touch()
                        try: child.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                            if child.poll() is None: child.kill()
                            child.wait()
                        raise RuntimeError('Отменено')
                if child.returncode: raise RuntimeError('Backend завершился с ошибкой; проверьте logs')
            if stop.is_set(): raise RuntimeError('Отменено')
            return 'Backend завершён; полнота загрузки не подтверждена, проверьте logs'
    finally: lock.unlock()
