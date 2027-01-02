# tokmod

Ergänzungen für [Tokamak](https://tokam.ac/) (und weitgehend auch KDE Linux), ohne das System selbst zu patchen:

- **Tastaturprofile** für das ganze System: `omarchy`, `macos` oder eigene, jederzeit umschaltbar und rücknehmbar.
- **Ein KI-Agent**, der das System kennt und es verwaltet, in einem Terminal, das von oben ins Bild klappt. Voreinstellung ist [OMP](https://omp.sh/), jeder andere Agent für das Terminal geht auch.
- **Eine Historie** der Einstellungen: jede Änderung, auch die des Agenten, lässt sich einzeln zurücknehmen.
- **foot** als Standard-Terminal.
- **Zsh** als Login-Shell. KDE Linux ist schon so eingestellt; geprüft und bei Bedarf geändert wird es trotzdem.

## Installieren

In einem Terminal der Plasma-Sitzung:

```sh
git clone https://github.com/cstreil/tokmod.git ~/.local/share/tokmod && ~/.local/share/tokmod/install.sh
```

Solange das Repo privat ist, fragt Git nach dem GitHub-Namen und einem [Zugangstoken](https://github.com/settings/personal-access-tokens) mit Leserecht. Ist es öffentlich, geht auch:

```sh
curl -fsSL https://raw.githubusercontent.com/cstreil/tokmod/main/install.sh | sh
```

Danach einmal neu starten. Optionen: `--profile macos`, `--no-remap`, `--no-agent`, `--no-foot` (bei `curl` als `sh -s -- --profile macos`).

**Aktualisieren:** `git -C ~/.local/share/tokmod pull && ~/.local/share/tokmod/install.sh`. Eigene Profile in `~/.config/tokmod` bleiben.

**Entfernen:** `~/.local/share/tokmod/uninstall.sh`. Der Agent, Zsh, die eigenen Profile und die Historie (`~/.local/state/tokmod/history`) bleiben.

Wird der Ordner verschoben, `install.sh` dort noch einmal ausführen.

## Tastatur

Zwei Ebenen:

| Ebene | Beispiel | Technik | Root |
| --- | --- | --- | --- |
| Fenster, Desktop, Programme starten | Meta+W schließt das Fenster | Plasmas eigene Kurzbefehle | nein |
| In allen Programmen | Meta+C kopiert | [xremap](https://github.com/xremap/xremap) | einmal |

```sh
tokmod keys list                 # Profile
tokmod keys actions fenster      # IDs und Tasten aller Aktionen, mit Filter
tokmod keys restore              # zurück zu den Tasten vor dem ersten Profil
tokmod remap install omarchy     # Tasten in Programmen; danach einmal neu starten
tokmod remap status              # wo es hakt, wenn Meta+C im Terminal nicht kopiert
tokmod remap uninstall
```

Eine Taste, die ein Profil belegt, wird allen anderen Aktionen weggenommen. `restore` gibt sie zurück. Was man bei aktivem Profil in den Systemeinstellungen an denselben Aktionen ändert, geht beim nächsten `apply` oder `restore` verloren: besser ins eigene Profil schreiben.

**Notbremse für xremap: Strg+Alt+Umschalt+Esc.** Sie gilt bis zum nächsten Start.

### Eigenes Profil

`~/.config/tokmod/profiles/meins.toml`, nur mit den Unterschieden:

```toml
extends = "omarchy"

[shortcuts.kwin]
"Window Close" = ["Meta+Q"]     # IDs aus "tokmod keys actions"
"Overview" = ["Meta+A"]

[launchers.terminal]
command = ["konsole"]

[launchers.musik]
name = "Musik"
command = ["flatpak", "run", "com.spotify.Client"]
keys = ["Meta+Shift+M"]
```

`[]` nimmt einer Aktion alle Tasten. Tasten in Programmen stehen in einer xremap-Datei: `remap = "meins.yml"`, Vorlagen in `remap/`.

### Was anders ist als im Vorbild

- **omarchy:** Tiling und Fensterwechsel wie in Plasma: Meta+Pfeile rasten am Rand ein, Meta+Alt+Pfeile wechseln das Fenster. Meta+Strg+Umschalt+Pfeile verschieben das Fenster auf einen anderen Bildschirm (bei Plasma: auf die Nachbar-Arbeitsfläche). Meta allein öffnet den Starter nicht mehr, sondern Meta+Alt+Leertaste; Meta+Leertaste öffnet die Suche.
- **macos:** Command ist die Taste links neben der Leertaste (Alt), Option die Windows-Taste. Braucht xremap. Die rechte Alt-Taste bleibt AltGr.
- Meta+Umschalt+Ziffer braucht auf normalem KDE Linux das Zeichen der Taste (`Meta+!`). Tokamak kann beides.

## Agent

**Meta und die Taste links neben der 1** klappt ihn ein und aus, ebenso Meta+Strg+Umschalt+A (Profil `macos`: Strg+Alt+Umschalt+A). Auf deutschen Tastaturen ist die Taste links neben der 1 eine Tottaste, und KWin kann Tottasten nicht als Kurzbefehl binden. Die Remapper-Dateien legen sie deshalb auf F19 um; ohne Remapper geht Meta+Strg+Umschalt+A. Er läuft als Dienst `tokmod-agent` im Hintergrund weiter, auch ausgeblendet. Beim ersten Öffnen meldet man OMP an und wählt ein Modell. Beendet man ihn, startet Enter ihn neu.

`tokmod agent` startet einen zweiten in jedem anderen Terminal.

Größe und Tempo (Prozent des Bildschirms, Millisekunden), danach `tokmod panel install`:

```sh
kwriteconfig6 --file kwinrc --group Script-tokmod-agent --key Width 60
kwriteconfig6 --file kwinrc --group Script-tokmod-agent --key Height 40
kwriteconfig6 --file kwinrc --group Script-tokmod-agent --key Duration 0
```

Ein anderer Agent, `~/.config/tokmod/config.toml`:

```toml
[agent]
command = ["pi"]
```

Danach `systemctl --user restart tokmod-agent`.

Was der Agent über das System weiß, steht in `skills/tokamak-system/SKILL.md`. Agenten, die `~/.agents/skills` lesen, finden es dort, Claude Code über `~/.claude/skills`.

### Was ihn begrenzt

- **Ohne Root kann er am System nichts ändern.** Root gibt es nur über `run0` mit der Passwortabfrage von Plasma. Den Befehl dort lesen, bevor man zustimmt.
- **Im Home-Ordner hält ihn nichts auf.** Nachfragen ist eine Anweisung im Skill, keine Sperre. Was er an Einstellungen ändert, steht in der Historie; andere Dateien und die Historie selbst könnte er löschen. Er kann lesen, was du lesen kannst, und was er liest, geht an den Anbieter des Modells. Wer das nicht will, nimmt ein lokales Modell.
- xremap läuft unter einem eigenen Benutzer, damit weder der Agent noch andere Programme die Tastatur mitlesen können.

## Historie

Ein Dienst sichert geänderte Einstellungen jede Minute in ein lokales Git-Repo, egal wer sie geändert hat. Der Agent trägt seine Änderungen zusätzlich mit Begründung ein. Nichts davon verlässt den Rechner.

```sh
tokmod history log                   # alle Versionen; mit Datei: nur deren
tokmod history show ID               # was sie geändert hat
tokmod history undo ID               # nur diese zurücknehmen, spätere bleiben
tokmod history restore ID DATEI      # ganze Datei wie in dieser Version; ID^ ist die davor
```

- **Drin:** KDE-Einstellungen, Shell, foot, eigene Dienste, Starter, Widgets, `~/.local/bin` und was in `/etc` ohne Root lesbar ist. Dort fragt `undo` nach dem Passwort.
- **Nicht drin:** Ordner anderer Programme in `~/.config` (Browserprofile, Logins), Dateien, deren Name nach Zugangsdaten klingt, Dateien über 512 KB und die Tastenkürzel (dafür `tokmod keys`). Steht ein Passwort in einer gesicherten Datei, bleibt es auch nach dem Löschen in der Historie.
- Änderungen innerhalb derselben Minute landen zusammen in einer Version, wenn niemand `tokmod history save -m "…"` aufruft.
- Mehr aufnehmen, in `~/.config/tokmod/config.toml`:

```toml
[history]
extra = ["~/.config/mpv", "~/.config/nvim"]
```

## foot

foot fehlt im Image. `tokmod foot install` holt Archs Pakete (feste Versionen, geprüfte Prüfsummen) nach `~/.local/share/tokmod-foot`, ohne Root. Einstellungen: `~/.config/foot/foot.ini`.

- Updates kommen nicht von selbst, sondern mit einer neuen Version dieses Repos (`PACKAGES` in `tokmod/terminal.py`).
- Startet foot nach einem Systemupdate nicht mehr, nehmen das Agent-Terminal und Meta+Enter Konsole.
- Das eingebaute Terminal in Dolphin und Kate bleibt das von Konsole.

## Prüfen

```sh
python3 -m unittest discover -s tests   # Logik
bin/tokmod keys check                   # alle Profile, auch mit xremap
tests/e2e/run.sh                        # Tasten, Panel, foot in einer echten Plasma-Sitzung im Container (podman, einige GB)
tests/e2e/install.sh                    # Installer, Deinstaller, Zsh; prüft den letzten Commit
```
