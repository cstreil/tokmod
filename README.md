# tokmod

Zwei Ergänzungen für [Tokamak](https://tokam.ac/) (und weitgehend auch KDE Linux), ohne das System selbst zu patchen:

- **Tastaturprofile** für das ganze System: `omarchy`, `macos` oder eigene, jederzeit umschaltbar und rücknehmbar.
- **Ein KI-Agent**, der das System kennt und es verwaltet. Voreinstellung ist A0 Lite, jeder andere Agent für das Terminal geht auch.

Braucht nur Python ab 3.11 und systemd, beides ist vorhanden.

## Einrichten

```sh
git clone <dieses Repo> ~/tokmod && cd ~/tokmod
bin/tokmod setup                    # verlinkt tokmod nach ~/.local/bin und den Skill nach ~/.agents/skills
tokmod keys apply omarchy --dry-run # zeigt, was sich ändert
tokmod keys apply omarchy
```

Wird der Ordner später verschoben, beides noch einmal ausführen.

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
command = ["kitty"]

[launchers.musik]
name = "Musik"
command = ["flatpak", "run", "com.spotify.Client"]
keys = ["Meta+Shift+M"]
```

`[]` nimmt einer Aktion alle Tasten. Tasten in Programmen stehen in einer xremap-Datei: `remap = "meins.yml"`, Vorlagen in `remap/`.

### Was anders ist als im Vorbild

- **omarchy:** Kein Tiling. Meta+Pfeile wechseln das Fenster, Meta+Umschalt+Pfeile lassen es am Rand einrasten. Meta allein öffnet den Starter nicht mehr, sondern Meta+Alt+Leertaste; Meta+Leertaste öffnet die Suche.
- **macos:** Command ist die Taste links neben der Leertaste (Alt), Option die Windows-Taste. Braucht xremap. Die rechte Alt-Taste bleibt AltGr.
- Meta+Umschalt+Ziffer braucht auf normalem KDE Linux das Zeichen der Taste (`Meta+!`). Tokamak kann beides.

## Agent

A0 Lite installieren und einmal den Anbieter einrichten:

```sh
curl -LsSf https://a0lite.agent-zero.ai/install.sh | sh
tokmod agent
```

Ihn startet auch Meta+Strg+Umschalt+A, im Profil `macos` Strg+Alt+Umschalt+A.

Ein anderer Agent, `~/.config/tokmod/config.toml`:

```toml
[agent]
command = ["pi"]
```

Was der Agent über das System weiß, steht in `skills/tokamak-system/SKILL.md`. Agenten, die `~/.agents/skills` lesen, finden es dort, Claude Code über `~/.claude/skills`.

### Was ihn begrenzt

- **Ohne Root kann er am System nichts ändern.** Root gibt es nur über `run0` mit der Passwortabfrage von Plasma. Den Befehl dort lesen, bevor man zustimmt.
- **Im Home-Ordner hält ihn nichts auf.** Nachfragen und Sichern (`tokmod backup`) sind Anweisungen im Skill, keine Sperre. Er kann lesen, was du lesen kannst, und was er liest, geht an den Anbieter des Modells. Wer das nicht will, nimmt ein lokales Modell.
- xremap läuft unter einem eigenen Benutzer, damit weder der Agent noch andere Programme die Tastatur mitlesen können.

## Entfernen

```sh
tokmod keys restore
tokmod remap uninstall   # falls installiert
tokmod unsetup
```

## Prüfen

```sh
python3 -m unittest discover -s tests   # Logik
bin/tokmod keys check                   # alle Profile, auch mit xremap
tests/e2e/run.sh                        # in einer echten Plasma-Sitzung im Container (podman, einige GB)
```
