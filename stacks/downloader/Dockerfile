# Same tools as the host (Arch), so `song` and `manhwa` behave identically.
# Packages are installed fresh on every build — rebuild.sh runs weekly to keep yt-dlp/gallery-dl current.
FROM archlinux:base-20261206.0.635019
RUN pacman -Syu --noconfirm --needed python python-mutagen yt-dlp yt-dlp-ejs deno ffmpeg \
      gallery-dl procps-ng curl grep gawk findutils sed \
 && pacman -Scc --noconfirm
COPY app.py /app/app.py
CMD ["python3", "-I", "-u", "/app/app.py"]
