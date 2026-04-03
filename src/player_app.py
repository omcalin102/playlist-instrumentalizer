import json
import random
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog

import pygame


ROOT = Path(__file__).resolve().parents[1]
AUDIO_DIR = ROOT / "output_audio"
DATA_DIR = ROOT / "data"
PLAYLISTS_FILE = DATA_DIR / "playlists.json"

SUPPORTED_EXTENSIONS = {".mp3", ".wav", ".ogg"}

pygame.init()
pygame.mixer.init()


class AudioPlayerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Local Instrumental Player")
        self.root.geometry("980x620")

        DATA_DIR.mkdir(exist_ok=True)
        if not PLAYLISTS_FILE.exists():
            PLAYLISTS_FILE.write_text(json.dumps({"playlists": {}}, indent=2), encoding="utf-8")

        self.all_tracks = self.scan_audio_files()
        self.playlists = self.load_playlists()

        self.current_track_list = self.all_tracks.copy()
        self.current_index = None
        self.current_playlist_name = None

        self.is_paused = False
        self.loop_one = tk.BooleanVar(value=False)
        self.shuffle_mode = tk.BooleanVar(value=False)

        self.build_ui()
        self.refresh_library_listbox()
        self.refresh_playlist_listbox()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.poll_track_end()

    def scan_audio_files(self):
        AUDIO_DIR.mkdir(exist_ok=True)
        files = [
            p for p in AUDIO_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        ]
        files.sort(key=lambda p: p.name.lower())
        return files

    def load_playlists(self):
        try:
            data = json.loads(PLAYLISTS_FILE.read_text(encoding="utf-8"))
            return data.get("playlists", {})
        except Exception:
            return {}

    def save_playlists(self):
        data = {"playlists": self.playlists}
        PLAYLISTS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def build_ui(self):
        main = tk.Frame(self.root)
        main.pack(fill="both", expand=True, padx=10, pady=10)

        left = tk.Frame(main)
        left.pack(side="left", fill="both", expand=True)

        right = tk.Frame(main)
        right.pack(side="right", fill="y", padx=(10, 0))

        # Library section
        tk.Label(left, text="Audio Library", font=("Segoe UI", 12, "bold")).pack(anchor="w")

        self.library_listbox = tk.Listbox(left, selectmode=tk.EXTENDED, width=70, height=22)
        self.library_listbox.pack(fill="both", expand=True, pady=(5, 10))

        library_buttons = tk.Frame(left)
        library_buttons.pack(fill="x", pady=(0, 10))

        tk.Button(library_buttons, text="Refresh Library", command=self.refresh_library).pack(side="left", padx=2)
        tk.Button(library_buttons, text="Play Selected", command=self.play_selected_from_library).pack(side="left", padx=2)
        tk.Button(library_buttons, text="Add Selected to Playlist", command=self.add_selected_to_playlist).pack(side="left", padx=2)

        # Now playing
        self.now_playing_var = tk.StringVar(value="Now Playing: Nothing")
        tk.Label(left, textvariable=self.now_playing_var, font=("Segoe UI", 11)).pack(anchor="w", pady=(5, 5))

        controls = tk.Frame(left)
        controls.pack(fill="x", pady=(0, 10))

        tk.Button(controls, text="Previous", width=10, command=self.play_previous).pack(side="left", padx=3)
        tk.Button(controls, text="Play", width=10, command=self.play_selected_from_library).pack(side="left", padx=3)
        tk.Button(controls, text="Pause", width=10, command=self.pause_track).pack(side="left", padx=3)
        tk.Button(controls, text="Stop", width=10, command=self.stop_track).pack(side="left", padx=3)
        tk.Button(controls, text="Next", width=10, command=self.play_next).pack(side="left", padx=3)

        toggles = tk.Frame(left)
        toggles.pack(fill="x", pady=(0, 10))

        tk.Checkbutton(toggles, text="Shuffle", variable=self.shuffle_mode).pack(side="left", padx=5)
        tk.Checkbutton(toggles, text="Loop Current Song", variable=self.loop_one).pack(side="left", padx=5)

        # Playlists section
        tk.Label(right, text="Playlists", font=("Segoe UI", 12, "bold")).pack(anchor="w")

        self.playlist_listbox = tk.Listbox(right, width=32, height=12)
        self.playlist_listbox.pack(pady=(5, 10))
        self.playlist_listbox.bind("<<ListboxSelect>>", lambda event: self.load_selected_playlist_tracks())

        playlist_buttons = tk.Frame(right)
        playlist_buttons.pack(fill="x", pady=(0, 10))

        tk.Button(playlist_buttons, text="New", width=10, command=self.create_playlist).grid(row=0, column=0, padx=2, pady=2)
        tk.Button(playlist_buttons, text="Rename", width=10, command=self.rename_playlist).grid(row=0, column=1, padx=2, pady=2)
        tk.Button(playlist_buttons, text="Delete", width=10, command=self.delete_playlist).grid(row=1, column=0, padx=2, pady=2)
        tk.Button(playlist_buttons, text="Load", width=10, command=self.load_selected_playlist_tracks).grid(row=1, column=1, padx=2, pady=2)

        tk.Label(right, text="Tracks in Playlist", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(5, 0))

        self.playlist_tracks_listbox = tk.Listbox(right, selectmode=tk.EXTENDED, width=32, height=12)
        self.playlist_tracks_listbox.pack(pady=(5, 10))

        playlist_track_buttons = tk.Frame(right)
        playlist_track_buttons.pack(fill="x")

        tk.Button(playlist_track_buttons, text="Play Track", width=14, command=self.play_selected_from_playlist).grid(row=0, column=0, padx=2, pady=2)
        tk.Button(playlist_track_buttons, text="Remove Track", width=14, command=self.remove_selected_from_playlist).grid(row=0, column=1, padx=2, pady=2)

    def refresh_library(self):
        self.all_tracks = self.scan_audio_files()
        self.refresh_library_listbox()

    def refresh_library_listbox(self):
        self.library_listbox.delete(0, tk.END)
        for track in self.all_tracks:
            self.library_listbox.insert(tk.END, track.name)

    def refresh_playlist_listbox(self):
        self.playlist_listbox.delete(0, tk.END)
        for name in sorted(self.playlists.keys(), key=str.lower):
            self.playlist_listbox.insert(tk.END, name)

    def get_selected_playlist_name(self):
        selection = self.playlist_listbox.curselection()
        if not selection:
            return None
        return self.playlist_listbox.get(selection[0])

    def create_playlist(self):
        name = simpledialog.askstring("New Playlist", "Enter playlist name:")
        if not name:
            return
        if name in self.playlists:
            messagebox.showerror("Error", "A playlist with that name already exists.")
            return
        self.playlists[name] = []
        self.save_playlists()
        self.refresh_playlist_listbox()

    def rename_playlist(self):
        old_name = self.get_selected_playlist_name()
        if not old_name:
            messagebox.showwarning("No playlist selected", "Select a playlist first.")
            return

        new_name = simpledialog.askstring("Rename Playlist", "Enter new playlist name:", initialvalue=old_name)
        if not new_name or new_name == old_name:
            return
        if new_name in self.playlists:
            messagebox.showerror("Error", "A playlist with that name already exists.")
            return

        self.playlists[new_name] = self.playlists.pop(old_name)
        self.save_playlists()
        self.refresh_playlist_listbox()
        self.current_playlist_name = new_name
        self.load_playlist_by_name(new_name)

    def delete_playlist(self):
        name = self.get_selected_playlist_name()
        if not name:
            messagebox.showwarning("No playlist selected", "Select a playlist first.")
            return

        confirm = messagebox.askyesno("Delete Playlist", f"Delete playlist '{name}'?")
        if not confirm:
            return

        self.playlists.pop(name, None)
        self.save_playlists()
        self.refresh_playlist_listbox()
        self.playlist_tracks_listbox.delete(0, tk.END)

        if self.current_playlist_name == name:
            self.current_playlist_name = None
            self.current_track_list = self.all_tracks.copy()

    def add_selected_to_playlist(self):
        selection = self.library_listbox.curselection()
        if not selection:
            messagebox.showwarning("No tracks selected", "Select one or more tracks from the library.")
            return

        playlist_name = self.get_selected_playlist_name()
        if not playlist_name:
            messagebox.showwarning("No playlist selected", "Select a playlist first.")
            return

        existing = set(self.playlists.get(playlist_name, []))
        for index in selection:
            track_name = self.library_listbox.get(index)
            if track_name not in existing:
                self.playlists[playlist_name].append(track_name)

        self.save_playlists()
        self.load_playlist_by_name(playlist_name)

    def remove_selected_from_playlist(self):
        playlist_name = self.get_selected_playlist_name()
        if not playlist_name:
            messagebox.showwarning("No playlist selected", "Select a playlist first.")
            return

        selection = self.playlist_tracks_listbox.curselection()
        if not selection:
            messagebox.showwarning("No tracks selected", "Select one or more tracks to remove.")
            return

        selected_names = [self.playlist_tracks_listbox.get(i) for i in selection]
        self.playlists[playlist_name] = [
            name for name in self.playlists[playlist_name]
            if name not in selected_names
        ]
        self.save_playlists()
        self.load_playlist_by_name(playlist_name)

    def load_selected_playlist_tracks(self):
        name = self.get_selected_playlist_name()
        if not name:
            return
        self.load_playlist_by_name(name)

    def load_playlist_by_name(self, playlist_name):
        self.current_playlist_name = playlist_name
        track_names = self.playlists.get(playlist_name, [])

        self.playlist_tracks_listbox.delete(0, tk.END)
        for name in track_names:
            self.playlist_tracks_listbox.insert(tk.END, name)

        name_to_path = {p.name: p for p in self.all_tracks}
        self.current_track_list = [name_to_path[name] for name in track_names if name in name_to_path]

    def play_selected_from_library(self):
        selection = self.library_listbox.curselection()
        if not selection:
            messagebox.showwarning("No track selected", "Select a track from the library.")
            return

        self.current_track_list = self.all_tracks.copy()
        self.current_playlist_name = None
        self.current_index = selection[0]
        self.play_current_track()

    def play_selected_from_playlist(self):
        playlist_name = self.get_selected_playlist_name()
        if not playlist_name:
            messagebox.showwarning("No playlist selected", "Select a playlist first.")
            return

        selection = self.playlist_tracks_listbox.curselection()
        if not selection:
            messagebox.showwarning("No track selected", "Select a track from the playlist.")
            return

        self.load_playlist_by_name(playlist_name)
        self.current_index = selection[0]
        self.play_current_track()

    def play_current_track(self):
        if self.current_index is None:
            return
        if not self.current_track_list:
            return
        if not (0 <= self.current_index < len(self.current_track_list)):
            return

        track_path = self.current_track_list[self.current_index]

        try:
            pygame.mixer.music.load(str(track_path))
            pygame.mixer.music.play()
            self.is_paused = False
            self.now_playing_var.set(f"Now Playing: {track_path.name}")
        except Exception as exc:
            messagebox.showerror("Playback Error", f"Could not play file:\n{track_path}\n\n{exc}")

    def pause_track(self):
        if pygame.mixer.music.get_busy() and not self.is_paused:
            pygame.mixer.music.pause()
            self.is_paused = True
        elif self.is_paused:
            pygame.mixer.music.unpause()
            self.is_paused = False

    def stop_track(self):
        pygame.mixer.music.stop()
        self.is_paused = False
        self.now_playing_var.set("Now Playing: Nothing")

    def play_next(self):
        if not self.current_track_list:
            return

        if self.current_index is None:
            self.current_index = 0
        else:
            if self.shuffle_mode.get():
                self.current_index = random.randint(0, len(self.current_track_list) - 1)
            else:
                self.current_index = (self.current_index + 1) % len(self.current_track_list)

        self.play_current_track()

    def play_previous(self):
        if not self.current_track_list:
            return

        if self.current_index is None:
            self.current_index = 0
        else:
            self.current_index = (self.current_index - 1) % len(self.current_track_list)

        self.play_current_track()

    def poll_track_end(self):
        if not hasattr(self, "_was_busy"):
            self._was_busy = False

        is_busy = pygame.mixer.music.get_busy()

        if self._was_busy and not is_busy and not self.is_paused:
            if self.current_index is not None and self.current_track_list:
                if self.loop_one.get():
                    self.play_current_track()
                else:
                    self.play_next()

        self._was_busy = is_busy
        self.root.after(1000, self.poll_track_end)

    def on_close(self):
        pygame.mixer.music.stop()
        pygame.quit()
        self.root.destroy()


def main():
    root = tk.Tk()

    ICON_PATH = ROOT / "assets" / "MyPlay.ico"
    try:
        root.iconbitmap(str(ICON_PATH))
    except Exception:
        pass

    app = AudioPlayerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()