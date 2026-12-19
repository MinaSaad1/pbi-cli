# Troubleshooting pbi-cli

This guide is organised by what you see on screen. Find your error text or symptom in the list, then follow the cause, the fix and the check.

Some fixes depend on pull requests that are not merged yet. Those are marked **from the next release**. Until then, the "today" instructions apply to the version on PyPI (3.12.0).

Power BI format facts in this guide come from Microsoft Learn. The pages are linked in each section and listed under [Sources](#sources) at the end.

**Jump to**

- [Before anything else: which file do you have open?](#before-anything-else-which-file-do-you-have-open)
- [Error: No PBIR report found](#error-no-pbir-report-found)
- [The report uses PBIR-Legacy (report.json but no definition folder)](#the-report-uses-pbir-legacy-reportjson-but-no-definition-folder)
- [A command changed the wrong report (several .Report folders)](#a-command-changed-the-wrong-report-several-report-folders)
- [No running Power BI Desktop instance found](#no-running-power-bi-desktop-instance-found)
- [Connected, but to the wrong file, or "Connection failed" after restarting Desktop](#connected-but-to-the-wrong-file-or-connection-failed-after-restarting-desktop)
- [pythonnet is required / .NET or TOM fails to load](#pythonnet-is-required--net-or-tom-fails-to-load)
- [pbi: command not found, or "No such command 'skills'"](#pbi-command-not-found-or-no-such-command-skills)
- [Claude Code does not use the pbi-cli skills](#claude-code-does-not-use-the-pbi-cli-skills)
- [pbi report reload lost my changes](#pbi-report-reload-lost-my-changes)
- [Power BI Desktop is not running. No sync needed. (but it is)](#power-bi-desktop-is-not-running-no-sync-needed-but-it-is)
- [pywin32 is not installed](#pywin32-is-not-installed)
- [Desktop closes and reopens after every command](#desktop-closes-and-reopens-after-every-command)
- [Theme problems](#theme-problems)
- [The page is blank or a visual shows an error in Desktop](#the-page-is-blank-or-a-visual-shows-an-error-in-desktop)
- [Desktop will not open the project (only an Activity ID)](#desktop-will-not-open-the-project-only-an-activity-id)
- [Power BI Report Server, macOS and virtual machines](#power-bi-report-server-macos-and-virtual-machines)
- [pbi --version shows an old number](#pbi---version-shows-an-old-number)
- [How to file a good bug report](#how-to-file-a-good-bug-report)

---

## Before anything else: which file do you have open?

pbi-cli has two layers, and they need different things:

| Layer | Commands | Needs |
|---|---|---|
| Semantic model | `pbi connect`, `pbi measure`, `pbi dax`, `pbi table`, ... | Power BI Desktop running with any file open, `.pbix` or `.pbip` |
| Report | `pbi report`, `pbi visual`, `pbi filters`, `pbi bookmarks`, `pbi format` | A Power BI project (`.pbip`) saved in the PBIR format, on disk |

So `pbi connect` working tells you nothing about the report layer. A `.pbix` is a single file, and the report commands cannot edit it. They edit the files of a Power BI project.

A Power BI project saved from Desktop looks like this ([Power BI Desktop projects](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview)):

```
Project/
├── AdventureWorks.Report/
├── AdventureWorks.SemanticModel/
├── .gitignore
└── AdventureWorks.pbip
```

Inside the `.Report` folder, the report is stored in one of two formats ([Power BI Desktop project report folder](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report)):

| Format | What is on disk | pbi-cli |
|---|---|---|
| **PBIR** | `definition.pbir` plus a `definition\` folder with `report.json`, `version.json`, `pages\...` | Supported |
| **PBIR-Legacy** | `definition.pbir` plus a single `report.json` at the `.Report` root, no `definition\` folder | Not supported. Microsoft documents this `report.json` as not supporting external editing |

Check yours in PowerShell, from the project folder:

```powershell
Get-ChildItem -Recurse -Depth 2 | Select-Object FullName
```

You want to see `<Name>.Report\definition\report.json`. If you see `<Name>.Report\report.json` and no `definition` folder, read the [PBIR-Legacy section](#the-report-uses-pbir-legacy-reportjson-but-no-definition-folder).

---

## Error: No PBIR report found

```
Error: No PBIR report found. Run this command inside a .pbip project or pass --path to the .Report folder.
```

Reported in [#31](https://github.com/MinaSaad1/pbi-cli/issues/31).

**Cause.** pbi-cli looked in the current folder and up to five parent folders for `<Name>.Report\definition\report.json` and found none. The usual reasons, most common first:

1. You have a `.pbix` open. There is no PBIR folder on disk to edit.
2. The project is saved as PBIR-Legacy, so `definition\report.json` does not exist.
3. You are running the command from a folder that is not the project folder or below it.

**Fix.**

1. If you have a `.pbix`: in Power BI Desktop use **File > Save as** and save it as a Power BI project (`.pbip`). Microsoft notes this conversion can only be done in Desktop, not programmatically ([projects overview, FAQ](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview#frequently-asked-questions)).
2. If you see `report.json` directly under the `.Report` folder, follow the [PBIR-Legacy fix](#the-report-uses-pbir-legacy-reportjson-but-no-definition-folder).
3. Run from the project folder, or point at the report explicitly. `--path` is an option of the command group, so it goes before the subcommand:

```bash
cd "C:\Reports\Sales"
pbi report info

# or, from anywhere
pbi report --path "C:\Reports\Sales\Sales.Report" info
pbi report --path "C:\Reports\Sales\Sales.Report" list-pages
pbi visual --path "C:\Reports\Sales\Sales.Report" list --page overview
```

`--path` accepts the `.Report` folder, its `definition` folder, or a folder that contains a `.Report` folder.

Once the report is found, note that page commands take the page **name** (its folder name under `definition\pages\`, often a 20-character ID such as `90c2e07d8e84e7d5c026`), not the display name you see on the tab. `pbi report delete-page "Page 1"` fails with `Page 'Page 1' not found.` unless the folder is literally called `Page 1`. Look the name up first:

```bash
pbi --json report list-pages
pbi report delete-page 90c2e07d8e84e7d5c026
```

**From the next release** ([PR #34](https://github.com/MinaSaad1/pbi-cli/pull/34)): the error tells you which case you hit. A folder with only a `.pbix` says so and tells you to save as a project. A PBIR-Legacy report gets its own message. `--path` also accepts a `.pbip` file, and the `.Report` suffix match is no longer case-sensitive.

**Verify.**

```bash
pbi report info
pbi report validate
```

Both should print the report name and pages instead of the error.

---

## The report uses PBIR-Legacy (report.json but no definition folder)

**Cause.** The project was saved in the older PBIR-Legacy format. Its single `report.json` "doesn't support external editing", per Microsoft ([report.json](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report#reportjson)), so pbi-cli does not touch it. Today pbi-cli reports this as "No PBIR report found".

**Fix.** Convert it to PBIR in Power BI Desktop. Microsoft states that PBIR is generally available and the default format, and that when you edit and save a PBIR-Legacy report, Power BI converts it to PBIR automatically ([Convert existing report to PBIR](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report#convert-existing-report-to-pbir)):

1. Update Power BI Desktop to the current release. Microsoft says Desktop releases from before September 2026 keep reports in PBIR-Legacy.
2. Open the `.pbip`.
3. Make a small change (move a visual and move it back) and **Save**.

Desktop keeps a backup of the PBIR-Legacy version for 30 days:

- Microsoft Store version: `%USERPROFILE%\Microsoft\Power BI Desktop Store App\TempSaves\Backups`
- Executable installer version: `%USERPROFILE%\AppData\Local\Microsoft\Power BI Desktop\TempSaves\Backups`

**From the next release** ([PR #34](https://github.com/MinaSaad1/pbi-cli/pull/34)): pbi-cli detects this layout and says the report uses PBIR-Legacy, with the conversion steps, instead of the generic "not found" message.

**Verify.** `<Name>.Report\definition\report.json` now exists, and `pbi report info` works.

---

## A command changed the wrong report (several .Report folders)

Reported in [#26](https://github.com/MinaSaad1/pbi-cli/issues/26).

**Cause.** Microsoft allows several reports in one folder ([Open a Power BI Project](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview#open-a-power-bi-project)). In 3.12.0, auto-detection takes the first `.Report` folder the file system lists and does not check for others. With `A.Report` and `B.Report` side by side, a command run from the parent folder can write to either one, without a warning.

**Fix today.** Always pass `--path` when a folder holds more than one report:

```bash
pbi report --path ".\Sales.Report" add-page --display-name "Overview"
pbi visual --path ".\Sales.Report" list --page overview
```

**From the next release** ([PR #34](https://github.com/MinaSaad1/pbi-cli/pull/34)):

- If you run the command inside a `.Report` folder (or any folder below it), that report is used.
- Walking up, a single report is used as is. With several, the one a `.pbip` in that folder points to wins (its `artifacts[].report.path`, then its file name).
- If it is still ambiguous, the command stops with an error that lists the candidates:

```
Found 2 PBIR reports in 'C:\Reports': A.Report, B.Report. Pass --path to the .Report folder you want, or run the command inside that .Report folder.
```

This is a behaviour change: scripts that relied on the old silent pick need `--path`.

**Verify.** `pbi --json report info` shows the report you meant.

---

## No running Power BI Desktop instance found

```
Error: No running Power BI Desktop instance found.
  1. Open Power BI Desktop and load a .pbix file
  2. Run 'pbi connect' again, or specify manually: pbi connect -d localhost:<port>
```

**Cause.** `pbi connect` finds Desktop by reading the port file its local Analysis Services engine writes, `msmdsrv.port.txt`, in one of two folders:

- Executable installer: `%LOCALAPPDATA%\Microsoft\Power BI Desktop\AnalysisServicesWorkspaces\*\Data\`
- Microsoft Store: `%USERPROFILE%\Microsoft\Power BI Desktop Store App\AnalysisServicesWorkspaces\*\Data\`

No file found means one of:

- Desktop is open on the start screen with no file loaded. The engine only starts when a file is open.
- You are running the Power BI Desktop build optimized for Report Server, which installs separately ([Download Power BI Desktop](https://learn.microsoft.com/en-us/power-bi/fundamentals/desktop-get-the-desktop)). pbi-cli does not look in its folders. See [Report Server](#power-bi-report-server-macos-and-virtual-machines).
- You are not on Windows, or pbi-cli runs in a different Windows user account or machine than Desktop.

**Fix.**

1. Open a `.pbix` or `.pbip` in Desktop and wait until the model has loaded.
2. Run `pbi connect` again.
3. If it still fails, find the port yourself and pass it:

```powershell
$dirs = "$env:LOCALAPPDATA\Microsoft\Power BI Desktop\AnalysisServicesWorkspaces",
        "$env:USERPROFILE\Microsoft\Power BI Desktop Store App\AnalysisServicesWorkspaces"
Get-ChildItem $dirs -Recurse -Filter msmdsrv.port.txt -ErrorAction SilentlyContinue |
  ForEach-Object { "{0}  {1}" -f [Text.Encoding]::Unicode.GetString([IO.File]::ReadAllBytes($_.FullName)), $_.LastWriteTime }
```

```bash
pbi connect -d localhost:<port>
```

**Verify.**

```bash
pbi connections last
pbi --json table list
```

---

## Connected, but to the wrong file, or "Connection failed" after restarting Desktop

**Cause.**

- With two Desktop windows open, auto-detection picks the most recently written port file, which may not be the file you are looking at.
- Desktop gets a new port every time it opens a file. pbi-cli saves the last connection in `~/.pbi-cli/connections.json` and reuses it on every one-shot command. After you close and reopen Desktop, that saved port is dead and commands fail with `Connection failed: ...`.

**Fix.**

```bash
# reconnect after every Desktop restart
pbi connect

# with several Desktop windows, use the port of the one you want (see the PowerShell above)
pbi connect -d localhost:<port> -n sales
pbi connections list
```

Simplest rule: keep one Desktop window open while you work with pbi-cli.

**Verify.** `pbi --json measure list` returns the measures of the file you expect.

---

## pythonnet is required / .NET or TOM fails to load

You may see:

```
pythonnet is required for direct Power BI connection.
Install it with: pip install pythonnet
```

```
Bundled DLL directory not found: ...\pbi_cli\dlls
Reinstall pbi-cli-tool: pipx install pbi-cli-tool --force
```

or a `Connection failed:` message that mentions `clr`, `clr_loader`, `Microsoft.AnalysisServices` or a runtime that could not be created.

**Cause.** The semantic model commands load Microsoft's Analysis Services client libraries (TOM and ADOMD.NET) in process, through pythonnet on .NET Framework. The DLLs ship inside the package (`pbi_cli/dlls/`). Failures come from:

- Not running on Windows. .NET Framework is Windows only.
- pythonnet missing from the environment `pbi` runs in, usually because it was installed with `pip` into a different Python than the one pipx created.
- .NET Framework older than 4.7.2. Power BI Desktop itself requires .NET 4.7.2 or later ([minimum requirements](https://learn.microsoft.com/en-us/power-bi/fundamentals/desktop-get-the-desktop#minimum-requirements)), so a machine that runs Desktop normally has it.
- A broken or partial install (antivirus quarantining a DLL, an interrupted upgrade).

**Fix.**

1. Check the environment pbi-cli sees:

```bash
pbi setup
pbi setup --info
```

`pbi setup` prints `Environment is ready.` or lists what is missing. `--info` shows the DLL folder, how many DLLs it found (there should be five) and whether pythonnet is installed.

2. Reinstall cleanly, so pythonnet lands in the same environment:

```bash
pipx install pbi-cli-tool --force
```

If you installed with pip, reinstall with the same interpreter that runs `pbi`:

```bash
python -m pip install --force-reinstall pbi-cli-tool
```

3. Check the .NET Framework version (command from [Microsoft Learn](https://learn.microsoft.com/en-us/dotnet/framework/install/how-to-determine-which-versions-are-installed)). `True` means 4.7.2 or later:

```powershell
(Get-ItemPropertyValue -LiteralPath 'HKLM:SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' -Name Release) -ge 461808
```

**Verify.** `pbi setup` prints `Environment is ready.` and `pbi connect` succeeds with Desktop open.

---

## pbi: command not found, or "No such command 'skills'"

**Cause.**

- `pbi` not found: pip put the scripts in a folder that is not on your `PATH`. pipx handles this for you.
- `Error: No such command 'skills'`: the skills commands live on the `pbi-cli` command, not on `pbi` ([#18](https://github.com/MinaSaad1/pbi-cli/issues/18)). `pbi` is the tool, `pbi-cli` is setup.

**Fix.**

```bash
pipx install pbi-cli-tool
pipx ensurepath          # then open a new terminal
pbi-cli skills install   # not: pbi skills install
```

**Verify.** `pbi --version` prints a version, and `pbi-cli skills list` lists the skills.

---

## Claude Code does not use the pbi-cli skills

`pbi connect` prints this tip when skills are missing:

```
Tip: Claude Code skills not yet installed. Run 'pbi-cli skills install' to register pbi-cli skills with Claude Code.
```

The skills are optional. You can use every command by hand. They teach Claude Code which `pbi` command to run for a request.

**Fix.**

```bash
pbi-cli skills install           # asks before changing your global Claude Code config
pbi-cli skills install --yes     # no prompt
pbi-cli skills install --force   # overwrite after upgrading pbi-cli, so skills match the new version
```

This copies each skill to `~/.claude/skills/power-bi-*/SKILL.md` and appends a pbi-cli trigger block to `~/.claude/CLAUDE.md`. Both are global, so they apply to every Claude Code session. Start a new Claude Code session afterwards so it picks the skills up.

To remove them: `pbi-cli skills uninstall` (removes all skills and the CLAUDE.md block) or `pbi-cli skills uninstall --skill power-bi-dax`.

**Verify.**

```bash
pbi-cli skills list
```

Every skill should show `[installed]`. In Claude Code, ask "list the Power BI skills you have" or run `/skills`.

---

## pbi report reload lost my changes

Reported in [#24](https://github.com/MinaSaad1/pbi-cli/issues/24).

**What reload does.** Desktop holds the open report in memory. `pbi report reload` (and the auto-sync that runs after write commands) closes Desktop **with save**, writes back the PBIR files pbi-cli changed, then reopens the `.pbip`. It needs pywin32.

**Cause.** In 3.12.0, reload only protects PBIR files modified in the **last 5 seconds**. Anything older, for example files Claude Code edited directly, or commands run with `--no-sync` a minute earlier, is overwritten when Desktop saves its in-memory state.

**Fix today.** Pick one:

- Use Desktop's own reload instead. Since the August 2026 release, Power BI Desktop detects saved changes to project files and shows an **Apply external changes** banner ([Edit PBIP files outside Power BI Desktop](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-external-editing)). The workflow Microsoft documents:
  1. Save in Desktop before editing files externally.
  2. Run your pbi-cli commands with `--no-sync`.
  3. Select **Apply external changes** in Desktop.
  4. Review, then save in Desktop.

  If Desktop has unsaved changes, applying external changes discards them (Desktop warns you first). It reloads the whole report or model, not single visuals, and it resets filters and some UI state.
- Or run `pbi report reload` straight after the last write command, within a few seconds.

**From the next release** ([PR #33](https://github.com/MinaSaad1/pbi-cli/pull/33), still a draft until checked against a live Desktop): reload protects every definition file changed since the Desktop process started. For a file changed on disk, **disk wins**: unsaved Desktop edits to that same file are replaced. Folders that Desktop's save removed are recreated.

**Verify.** After reload, `pbi report info` and Desktop both show your change. If a reload ran, its JSON output lists `restored_files`.

---

## Power BI Desktop is not running. No sync needed. (but it is)

Reported in [#25](https://github.com/MinaSaad1/pbi-cli/issues/25).

**Cause.** pbi-cli identifies the Desktop window by the `.pbip` path on the Desktop process command line. If you started Desktop from the Start menu and then used **File > Open** (or the recent files list), the command line holds only the executable, so the window is skipped and sync reports "not running". The same happens when one Desktop window opened a second file.

**Fix today.** Close Desktop and open the project by double-clicking the `.pbip` (or launch `PBIDesktop.exe "C:\path\Sales.pbip"`). You can confirm what Desktop was started with:

```powershell
Get-CimInstance Win32_Process -Filter "Name='PBIDesktop.exe'" | Select-Object ProcessId, CommandLine
```

The `CommandLine` should contain your `.pbip` path.

**From the next release** ([PR #33](https://github.com/MinaSaad1/pbi-cli/pull/33), draft): when the command line names no file, pbi-cli matches the main window title, and accepts it only if it maps to exactly one `.pbip` that points at this report and exactly one window matches. If a Desktop window exists but cannot be identified, sync stops with instructions instead of the misleading "not running":

```
Power BI Desktop is running but the file it has open could not be identified as this report. Save in Desktop, close it, and reopen the .pbip (e.g. double-click it) so pbi-cli can sync it.
```

**Verify.** `pbi --json report reload` returns `"status": "success"` and Desktop reopens the file.

---

## pywin32 is not installed

```
pywin32 is not installed. Install with: pip install pywin32
Then pbi-cli can auto-sync Desktop after report changes.
For now: save in Desktop, close, reopen the .pbip file.
```

**Cause.** Reload and auto-sync drive the Desktop window through pywin32, which is an optional extra. With pipx, a plain `pip install pywin32` goes into a different environment and does not help.

**Fix.**

```bash
# pipx
pipx inject pbi-cli-tool pywin32

# pip
python -m pip install "pbi-cli-tool[reload]"
```

Or skip it and use Desktop's **Apply external changes** banner (see [reload](#pbi-report-reload-lost-my-changes)).

**Verify.** `pbi report reload` no longer prints the pywin32 message.

---

## Desktop closes and reopens after every command

**Cause.** By design. Report write commands (`add-page`, `visual add`, `set-theme`, ...) sync Desktop after each write, and the sync closes and reopens Desktop. It does not send a keyboard shortcut ([#8](https://github.com/MinaSaad1/pbi-cli/issues/8)).

**Fix.** For multi-step builds, add `--no-sync` on the group and sync once at the end:

```bash
pbi report --no-sync add-page --display-name "Overview" --name overview
pbi visual --no-sync add --page overview --type bar --name sales_bar
pbi visual --no-sync bind sales_bar --page overview --category "Date[Month]" --value "Sales[Revenue]"
pbi report reload
```

Run the final `reload` straight away, or use **Apply external changes** in Desktop. See [reload lost my changes](#pbi-report-reload-lost-my-changes) for why the timing matters today.

**Verify.** Desktop restarts once, at the end.

---

## Theme problems

### Desktop rewrites the theme entry on save, or the theme seems registered twice

Reported in [#27](https://github.com/MinaSaad1/pbi-cli/issues/27).

**Cause.** In 3.12.0, `pbi report set-theme` copies the theme file to `StaticResources\RegisteredResources\<file>.json` but registers it in `report.json` with `"type": 202` and `"path": "BaseThemes/<file>.json"`, which is not what Desktop writes. Desktop opens the report anyway and corrects the entry on its next save. Running `set-theme` again with a different file adds a second entry instead of replacing the first. Microsoft's rule for this folder is that every resource file must have a matching entry in `report.json` ([RegisteredResources](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report#registeredresources)).

**Fix today.** Either apply the theme in Desktop (**Design** ribbon > **Import theme**, [Use report themes](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-report-themes#apply-a-custom-report-theme-json-file)) and save, or run `set-theme` once, open the project in Desktop and save so Desktop corrects the entry.

**From the next release** ([PR #32](https://github.com/MinaSaad1/pbi-cli/pull/32)): the theme is registered as `{"name": "<file>.json", "path": "<file>.json", "type": "CustomTheme"}`, matching reports saved by Desktop. Re-applying replaces the earlier custom theme entry (including old `202` entries) and removes the previous theme file. `get-theme` also finds themes written by older versions.

**Verify.**

```bash
pbi report get-theme
pbi report validate
```

### Desktop crashes or refuses the theme

**Cause.** A property in the theme JSON is not in the theme schema. Examples seen in [#10](https://github.com/MinaSaad1/pbi-cli/issues/10): `"radius"` inside border objects, a top-level `"page"` key, `"position"` under `dropShadow`.

**Fix.** Test the JSON in Desktop first: **Design** > **Import theme**. Microsoft documents that Desktop shows a dialog with error details when the theme file is not valid ([Use report themes](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-report-themes#apply-a-custom-report-theme-json-file)). Fix what it reports, then apply it. To see what will change against the theme the report uses now:

```bash
pbi report diff-theme -f my-theme.json
pbi report set-theme -f my-theme.json
```

**Verify.** The theme imports in Desktop without an error, and the project opens after `set-theme`.

---

## The page is blank or a visual shows an error in Desktop

From [#12](https://github.com/MinaSaad1/pbi-cli/issues/12), [#19](https://github.com/MinaSaad1/pbi-cli/issues/19) and [#10](https://github.com/MinaSaad1/pbi-cli/issues/10).

**Cause and fix, in order of likelihood.**

1. **The visual was added but never bound.** `pbi visual add` creates an empty container. Bind fields:

   ```bash
   pbi visual bind sales_bar --page overview --category "Date[Month]" --value "Sales[Revenue]"
   ```

2. **The field does not exist in the model.** `bind` writes the reference, it does not create measures. Since 3.12.0, `bind` prints a `warnings` entry for fields it cannot find. Check names and casing:

   ```bash
   pbi --json measure list
   pbi --json column list --table Sales
   ```

3. **A slicer or table column was bound as a Measure.** Fixed in 3.12.0 ([#19](https://github.com/MinaSaad1/pbi-cli/issues/19)). Upgrade, or force the kind:

   ```bash
   pipx upgrade pbi-cli-tool
   pbi visual bind region_slicer --page overview --field "Sales[Region]" --kind column
   ```

4. **Desktop has not loaded the change yet.** Reload, or use **Apply external changes**.

5. **A name Desktop ignores.** Microsoft requires page, visual and bookmark names (and their folder names) to be one or more letters, digits, underscores or hyphens. Otherwise Desktop ignores the folder ([PBIR naming convention](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report#pbir-naming-convention)). Use `--name sales_bar`, not `--name "Sales Bar"`. If you rename folders by hand, restart Desktop.

**Verify.**

```bash
pbi --json visual get sales_bar --page overview
pbi report validate --full
```

The visual shows bindings in `get`, and `validate` reports no errors.

---

## Desktop will not open the project (only an Activity ID)

**Cause.** A PBIR file breaks its JSON schema. Microsoft calls these blocking errors ([External changes to PBIR files](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report#external-changes-to-pbir-files)). Common ones from [#10](https://github.com/MinaSaad1/pbi-cli/issues/10):

- the `.pbip` `artifacts` list has a `dataset` entry. Only a `report` entry is valid there.
- `definition.pbir` has `datasetReference.byPath.path` set to `null`. Microsoft documents `byPath` as a relative path using `/` separators, and absolute paths are not supported ([definition.pbir](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report#definitionpbir)).
- an invalid theme property (see [Theme problems](#theme-problems)).

Other limits from Microsoft that cause save or open failures ([considerations and limitations](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview#considerations-and-limitations)):

- File paths over 260 characters. Keep the project in a short root folder such as `C:\pbi\Sales`.
- Files edited outside Desktop must be UTF-8 without BOM.
- Saving a project straight to OneDrive or SharePoint is not supported, and a synced OneDrive folder can cause failed saves.

**Fix.**

```bash
pbi report validate --full
```

Fix what it lists, or open the file it names in VS Code, which validates against the `$schema` at the top of each PBIR file.

**Verify.** `pbi report validate --full` is clean and Desktop opens the `.pbip`.

---

## Power BI Report Server, macOS and virtual machines

- **Power BI Report Server.** Microsoft states that Power BI Projects are not supported in the Desktop version optimized for Report Server ([considerations and limitations](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview#considerations-and-limitations)). The report layer cannot work there, and `pbi connect` does not look in that build's folders ([#11](https://github.com/MinaSaad1/pbi-cli/issues/11)). Use the standard Power BI Desktop.
- **macOS and Linux.** pbi-cli needs Windows, the same Windows session as Power BI Desktop, and .NET Framework.
- **Virtual machines.** Install pbi-cli (and Claude Code, if you use it) inside the Windows VM, next to Desktop. A process on the host cannot read the guest's port files or reach its `localhost`. Microsoft supports Desktop on Azure Virtual Desktop and Windows 365, and does not support it as a virtualized application such as a published Citrix app or in other virtual desktop environments ([Desktop in a virtualized environment](https://learn.microsoft.com/en-us/power-bi/fundamentals/desktop-get-the-desktop#power-bi-desktop-in-a-virtualized-environment)).

---

## pbi --version shows an old number

**Cause.** Releases before 3.12.0 reported a hardcoded version, for example 3.11.1 reported `3.10.10` ([#13](https://github.com/MinaSaad1/pbi-cli/issues/13), [#18](https://github.com/MinaSaad1/pbi-cli/issues/18)).

**Fix.**

```bash
pipx upgrade pbi-cli-tool
```

**Verify.** `pbi --version` and `pipx list --short` show the same version, 3.12.0 or later.

---

## How to file a good bug report

Open an issue at [github.com/MinaSaad1/pbi-cli/issues](https://github.com/MinaSaad1/pbi-cli/issues) and include:

1. **pbi-cli and environment**

   ```bash
   pbi --version
   pbi setup --info
   python --version
   pipx list --short
   ```

2. **Windows version**

   ```powershell
   [Environment]::OSVersion.Version
   (Get-CimInstance Win32_OperatingSystem).Caption
   ```

3. **Power BI Desktop version and install type.** In Desktop: **Help** > **About**, the **Version** line ([how to check](https://learn.microsoft.com/en-us/power-bi/fundamentals/desktop-get-the-desktop#match-a-specific-power-bi-desktop-version)). Say whether it is the Microsoft Store or the downloaded installer. Microsoft only supports the latest Desktop release, so update first if you can.

4. **Folder layout.** Run from the project root and paste the output:

   ```powershell
   Get-ChildItem -Recurse -Depth 3 | Where-Object { $_.FullName -notmatch '\\\.pbi\\' } | Select-Object FullName
   ```

   This shows at once whether you have a `.pbix`, PBIR or PBIR-Legacy, and how many `.Report` folders.

5. **The exact command and full output**, ideally with `--json`:

   ```bash
   pbi --json report info
   ```

6. **For sync problems**, what Desktop was started with:

   ```powershell
   Get-CimInstance Win32_Process -Filter "Name='PBIDesktop.exe'" | Select-Object ProcessId, CommandLine
   ```

**Before you paste files:** Microsoft notes that PBIR files such as `visual.json` or `bookmarks.json` can contain data values from your model, for example a filter value ([PBIR folder and files](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report#pbir-folder-and-files)). Remove anything confidential first.

---

## Sources

Microsoft Learn pages used for the Power BI and .NET facts above, checked on 2026-12-19:

- Power BI Desktop projects (PBIP): https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview
- Power BI Desktop project report folder (PBIR, PBIR-Legacy, definition.pbir, RegisteredResources, naming, conversion): https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report
- Edit Power BI Desktop project files outside Power BI Desktop (Apply external changes): https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-external-editing
- Download Power BI Desktop (requirements, Store vs installer, Report Server build, version check, virtualization): https://learn.microsoft.com/en-us/power-bi/fundamentals/desktop-get-the-desktop
- Use report themes in Power BI: https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-report-themes
- Determine which .NET Framework versions are installed: https://learn.microsoft.com/en-us/dotnet/framework/install/how-to-determine-which-versions-are-installed

pbi-cli behaviour is taken from the source on `master` (`src/pbi_cli/core/pbir_path.py`, `src/pbi_cli/utils/platform.py`, `src/pbi_cli/utils/desktop_sync.py`, `src/pbi_cli/core/report_backend.py`, `src/pbi_cli/commands/skills_cmd.py`) and from open pull requests #32, #33 and #34.
