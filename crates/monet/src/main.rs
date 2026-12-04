//! `monet`: play Windows games from Monet with one click.

/// Marks words people read, for tools/make-translations.py. They're said in the
/// person's language where they're shown: `say()` here, Settings' i18n, or the
/// session's `monet-quick say`.
macro_rules! t {
    ($text:literal) => {
        $text
    };
}

mod beta;
mod efivarfs;
mod esp;
mod rollback;
mod trip;
mod windows_setup;

use std::fs;
use std::ffi::CStr;
use std::io::{BufRead, IsTerminal, Write};
use std::os::unix::process::CommandExt;
use std::path::PathBuf;
use std::process::{Command, ExitCode};
use std::time::{SystemTime, UNIX_EPOCH};

use monet_core::boot::{self, BootEntry};
use monet_core::efi::{EfiError, EfiVars, GLOBAL_GUID, LAUNCH_VAR, MONET_GUID};
use monet_core::games::{self, Game, GameList};
use monet_core::request::{self, LaunchRequest};

use efivarfs::EfiVarFs;
use trip::{Method, Trip};
use windows_setup::Outcome;

const HELP: &str = "\
Monet: play Windows games with one click.

Usage:
  monet                     Show status
  monet play <game>         Restart in Windows and start a game
  monet play steam:730 --faceit
                            Restart in Windows and open FACEIT, then Counter-Strike 2
  monet windows             Restart in Windows
  monet windows --launchers Restart in Windows to sign in to the game launchers once
  monet windows --faceit    Restart in Windows to set up FACEIT with its own installers
  monet windows --update    Restart in Windows to update it and its games, then switch off
  monet games [--json]      List Windows games
  monet games --updated     When Windows games were last updated (Unix time), if ever
  monet doctor              Check that everything is set up
  monet update              Install the newest Monet and app updates (Monet starts
                            the new version at the next restart)
  monet update --check      Only look: is there anything new?
  monet update --beta       Install the newest beta: a Monet that's out for testing
                            before its release (that release replaces it by itself)
  monet update --check --beta
                            Also look for a beta
  monet auto-updates on|off Update by itself in the background (on unless turned off)
  monet rollback            Go back to the Monet from before the last update (at the
                            next restart)
  monet make-default        Start Monet by default when the PC turns on
  monet shortcuts           Add Windows games to the app menu

Options:
  --confirm                 Ask before restarting (used by the app menu)
";

type Res<T> = Result<T, String>;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    // Help must return before dispatching any command, including privileged helpers.
    if args.iter().any(|arg| arg == "--help") {
        print!("{HELP}");
        return ExitCode::SUCCESS;
    }
    if matches!(args.as_slice(), [helper, command, ..] if helper == "helper" && command == "switch-desktop") {
        let result = match args.as_slice() {
            [_, _, game, task, checkpoint] => {
                let optional = |value: &String| (!value.is_empty()).then(|| value.clone());
                helper_switch(optional(game), optional(task), optional(checkpoint), true)
            }
            _ => Err("Invalid Windows switch request.".into()),
        };
        return match result {
            Ok(()) => ExitCode::SUCCESS,
            Err(message) => {
                eprintln!("{message}");
                ExitCode::FAILURE
            }
        };
    }
    let confirm = args.iter().any(|a| a == "--confirm");
    let json = args.iter().any(|a| a == "--json");
    let check = args.iter().any(|a| a == "--check");
    let wants_beta = args.iter().any(|a| a == "--beta");
    let mut words = Vec::new();
    let mut iter = args.iter();
    while let Some(arg) = iter.next() {
        if arg == "--game" || arg == "--iso" || arg == "--task" || arg == "--checkpoint" {
            iter.next();
        } else if !arg.starts_with("--") {
            words.push(arg.as_str());
        }
    }

    let result = match words.as_slice() {
        [] if args.iter().any(|a| a == "--version") => {
            println!("monet {}", monet_core::VERSION);
            Ok(())
        }
        [] | ["status"] => status(),
        ["help"] => {
            print!("{HELP}");
            Ok(())
        }
        ["version"] => {
            println!("monet {}", monet_core::VERSION);
            Ok(())
        }
        ["games"] if args.iter().any(|a| a == "--updated") => {
            if let Some(when) = all_games().games_updated {
                println!("{when}");
            }
            Ok(())
        }
        ["games"] => list_games(json),
        ["play", id] if args.iter().any(|a| a == "--faceit") => switch(Some(id), Some("faceit"), confirm),
        ["play", id] => switch(Some(id), None, confirm),
        ["windows"] if args.iter().any(|a| a == "--first-run") => first_run_windows(),
        ["windows"] if args.iter().any(|a| a == "--launchers") => switch(None, Some("launchers"), confirm),
        ["windows"] if args.iter().any(|a| a == "--update") => switch(None, Some("update"), confirm),
        ["windows"] if args.iter().any(|a| a == "--faceit") => switch(None, Some("faceit-setup"), confirm),
        ["windows"] => switch(None, None, confirm),
        ["doctor"] => doctor(),
        ["make-default"] => elevate(&["helper", "make-default"]),
        ["update"] if check => {
            let helper: &[&str] = match (json, wants_beta) {
                (true, true) => &["helper", "update", "--check", "--json", "--beta"],
                (true, false) => &["helper", "update", "--check", "--json"],
                (false, true) => &["helper", "update", "--check", "--beta"],
                (false, false) => &["helper", "update", "--check"],
            };
            elevate(helper)
        }
        // A beta, only when asked for: the newest, or the one Settings showed.
        ["update", wanted @ ..] if wants_beta && wanted.len() <= 1 => {
            if wanted.iter().any(|tag| beta::Beta::parse(tag).is_none()) {
                Err("That isn't one of Monet's betas.".to_string())
            } else {
                let mut helper = vec!["helper", "update", "--beta"];
                helper.extend(wanted);
                elevate(&helper)
            }
        }
        ["update"] => elevate(&["helper", "update"]),
        ["helper", "update"] => inhibited_update(check, json, args.iter().any(|a| a == "--inhibited"), wants_beta, None),
        ["helper", "update", wanted] if wants_beta && !check =>
            inhibited_update(false, json, args.iter().any(|a| a == "--inhibited"), true, Some(*wanted)),
        ["auto-updates", which @ ("on" | "off")] => elevate(&["helper", "auto-updates", *which]),
        ["helper", "auto-updates", which @ ("on" | "off")] => helper_auto_updates(*which == "on"),
        ["rollback"] => elevate(&["helper", "rollback"]),
        ["helper", "rollback"] => helper_rollback(),
        ["shortcuts"] => shortcuts(),
        ["helper", "switch"] => helper_switch(option_value(&args, "--game"), option_value(&args, "--task"),
            option_value(&args, "--checkpoint"), args.iter().any(|a| a == "--guarded")),
        ["helper", "check-switch"] => helper_check_switch(),
        ["helper", "sync"] => helper_sync(),
        ["helper", "make-default"] => helper_make_default(),
        ["helper", "stage-windows"] => helper_stage_windows(args.iter().any(|a| a == "--unlock-saved")).map(|_| ()),
        ["helper", "start-windows-setup", guid, zone] => helper_start_windows_setup(guid, zone),
        ["helper", "prepare-windows"] => helper_prepare_windows(option_value(&args, "--iso")),
        ["setup-notice"] => {
            if let Some(message) = notice() {
                println!("{message}");
            }
            Ok(())
        }
        _ => Err("Unknown command. Run `monet help` to see what Monet can do.".to_string()),
    };

    match result {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            show_error(&message, confirm);
            ExitCode::FAILURE
        }
    }
}

fn option_value(args: &[String], name: &str) -> Option<String> {
    let pos = args.iter().position(|a| a == name)?;
    args.get(pos + 1).cloned()
}

fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn boot_id() -> Res<String> {
    fs::read_to_string("/proc/sys/kernel/random/boot_id")
        .map(|id| id.trim().to_owned())
        .map_err(|e| format!("Couldn't identify this boot: {e}"))
}

fn state_dir() -> PathBuf {
    std::env::var_os("MONET_STATE_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/var/lib/monet"))
}

fn games_cache() -> PathBuf {
    state_dir().join("games.json")
}

/// The games Monet Bridge found in Windows.
fn load_games() -> Option<GameList> {
    GameList::parse(&fs::read(games_cache()).ok()?).ok()
}

/// Games Monet always offers on Windows, even before Windows has them:
/// `share/monet/windows-games.json` (comes with Monet) and
/// `~/.config/monet/windows-games.json` (your own), both in the games-list format.
fn extra_games() -> Vec<Game> {
    let mut files: Vec<PathBuf> = windows_setup::share_dir().map(|d| d.join("windows-games.json")).into_iter().collect();
    if let Some(home) = std::env::var_os("HOME") {
        files.push(PathBuf::from(home).join(".config/monet/windows-games.json"));
    }
    files
        .iter()
        .filter_map(|f| GameList::parse(&fs::read(f).ok()?).ok())
        .flat_map(|l| l.games)
        .collect()
}

/// Everything that plays on Windows: what Windows has, plus the extras.
fn all_games() -> GameList {
    let mut list = load_games().unwrap_or_default();
    for game in extra_games() {
        if list.find(&game.id).is_none() {
            list.games.push(game);
        }
    }
    list.games.sort_by_key(|g| g.name.to_lowercase());
    list
}

fn windows_setup_status() -> Option<Outcome> {
    if load_games().is_some_and(|l| !l.games.is_empty()) {
        return Some(Outcome::Installed);
    }
    Outcome::from_code(&fs::read_to_string(state_dir().join(windows_setup::STATUS_FILE)).ok()?)
}

fn save_windows_setup_status(outcome: Outcome) {
    let _ = fs::create_dir_all(state_dir());
    let _ = fs::write(state_dir().join(windows_setup::STATUS_FILE), outcome.code());
}

/// A one-line message when the user needs to do something to finish setup.
/// Something the person should know at sign-in: a trip to Windows that went
/// wrong, or Windows setup that needs a hand.
fn notice() -> Option<String> {
    let trip = fs::read_to_string(trip_paths().notice()).unwrap_or_default();
    if !trip.trim().is_empty() {
        return Some(trip.trim().to_string());
    }
    setup_notice().map(str::to_string)
}

fn trip_paths() -> trip::Paths {
    trip::Paths::new(state_dir())
}

fn setup_notice() -> Option<&'static str> {
    match windows_setup_status()? {
        Outcome::DownloadFailed | Outcome::Failed | Outcome::NoSpace => {
            Some(t!("Windows isn't installed yet. Choose Windows in the app menu to finish setting it up."))
        }
        Outcome::BitLocker => Some(t!(
            "Windows is encrypted with BitLocker. Type its recovery key in Settings › Games & Controllers, \
             and Monet opens it and sets it up."
        )),
        Outcome::Hibernated => {
            Some(t!("Windows is asleep, so Monet can't set it up yet. Open Windows, choose Restart, and Monet finishes the rest."))
        }
        _ => None,
    }
}

fn efi() -> Res<EfiVarFs> {
    EfiVarFs::open().map_err(|_| {
        t!("This PC didn't start in UEFI mode, so Monet can't switch to Windows.").to_string()
    })
}

/// The Windows boot entry that can start (old, dead entries are skipped).
fn find_windows(efi: &dyn EfiVars) -> Res<BootEntry> {
    trip::choose(efi, &trip_paths())
        .ok_or_else(|| t!("Windows wasn't found on this PC. Install Windows first, then try again.").to_string())
}

fn ago(then: u64) -> String {
    let secs = now().saturating_sub(then);
    match secs {
        0..=89 => "just now".into(),
        90..=5399 => format!("{} minutes ago", (secs + 30) / 60),
        5400..=129_599 => format!("{} hours ago", (secs + 1800) / 3600),
        _ => format!("{} days ago", (secs + 43_200) / 86_400),
    }
}

// ---------------------------------------------------------------- user commands

fn status() -> Res<()> {
    println!("Monet {}\n", monet_core::VERSION);
    let windows = match efi() {
        Ok(efi) => match find_windows(&efi) {
            Ok(_) => t!("Ready").to_string(),
            Err(_) => t!("Not found").to_string(),
        },
        Err(_) => t!("Unavailable (not a UEFI system)").to_string(),
    };
    println!("  Windows   {windows}");
    match load_games() {
        Some(list) if !list.games.is_empty() => {
            let n = list.games.len();
            let noun = if n == 1 { "game" } else { "games" };
            println!("  Games     {n} Windows {noun}, updated {}", ago(list.updated));
        }
        _ => println!("  Games     None yet. Start Windows once with Monet Bridge installed."),
    }
    println!("\nRun `monet help` to see what Monet can do.");
    Ok(())
}

fn list_games(json: bool) -> Res<()> {
    let list = all_games();
    if json {
        println!("{}", serde_json::to_string(&list.games).map_err(|e| e.to_string())?);
        return Ok(());
    }
    if list.games.is_empty() {
        println!("No Windows games yet. Start Windows once with Monet Bridge installed.");
        return Ok(());
    }
    let width = list.games.iter().map(|g| g.name.chars().count()).max().unwrap_or(0);
    for game in &list.games {
        println!("{:width$}   {}", game.name, game.id);
    }
    Ok(())
}

fn switch(game: Option<&str>, task: Option<&str>, confirm: bool) -> Res<()> {
    if let Some(id) = game {
        if !games::is_valid_id(id) {
            return Err(format!("\"{id}\" isn't a game Monet knows. Run `monet games` to see the list."));
        }
    }
    if task.is_some_and(|t| !request::TASKS.contains(&t)) {
        return Err("Unknown command. Run `monet help` to see what Monet can do.".into());
    }
    // Check before asking anything, so problems show up right away.
    let efi = efi()?;
    if find_windows(&efi).is_err() && windows_setup_status().is_some_and(Outcome::is_fresh_install) {
        // Installing Windows downloads a lot and restarts: only when asked
        // (the app menu's Windows), never from a Play button.
        if !confirm {
            return Err(t!("Windows isn't installed yet. Choose Windows in the app menu to finish setting it up.").into());
        }
        return finish_windows_setup(true);
    }
    // Otherwise the helper finds Windows, or makes it a boot entry if the
    // PC lost it, and says so if it can't.

    if confirm {
        let name = game.and_then(|id| all_games().find(id).map(|g| g.name.clone()));
        // An app in Windows' Start menu (monet-quick's sheet asks first; this is for without it).
        let app = game.is_some_and(|id| id.starts_with("app:"));
        let title = match (&name, game, task) {
            (Some(name), _, Some("faceit")) => say(t!("Play %1 on FACEIT?"), &[name.as_str()]),
            (Some(name), _, _) => say(t!("Play %1 on Windows?"), &[name.as_str()]),
            (None, Some(_), _) if app => t!("Open in Windows?").to_string(),
            (None, Some(_), _) => t!("Play on Windows?").to_string(),
            (None, None, Some("launchers")) => t!("Sign in to your game launchers?").to_string(),
            (None, None, Some("faceit-setup")) => t!("Set up FACEIT in Windows?").to_string(),
            (None, None, Some(_)) => t!("Update Windows games?").to_string(),
            (None, None, None) => t!("Restart in Windows?").to_string(),
        };
        let text = match (game, task) {
            (Some(_), _) if app => t!("Your PC will restart in Windows and open it. Open apps will close."),
            (Some(_), Some("faceit")) => t!("Your PC will restart in Windows and open FACEIT, then the game. When you quit, it comes back to Monet."),
            (Some(_), _) => t!("Your PC will restart in Windows and start the game. When you quit, it comes back to Monet."),
            (None, Some("launchers")) => t!("Your PC will restart in Windows with your game launchers ready to sign in to. Open apps will close."),
            (None, Some("faceit-setup")) => t!("Your PC will restart in Windows, where FACEIT's own installers open for you. Accept their terms only if you agree, then sign in. Open apps will close."),
            (None, Some(_)) => t!("Your PC will restart in Windows, update it and your games, and switch off when they're done. Open apps will close."),
            (None, None) => t!("Your PC will restart in Windows. Open apps will close."),
        };
        let text = format!("{}\n\n{}", text, t!("Save your work first. Unsaved changes and private tabs aren't captured. Downloads stop during the restart; check Store's Downloads when you return."));
        if !ask(&title, &text, t!("Restart")) {
            return Ok(());
        }
    }

    // A session service survives closing the terminal or app that requested the switch.
    // Its single unit name also rejects overlapping requests before apps are touched.
    let error = || t!("Monet couldn't start the safe switch. Your PC hasn't restarted. Try again from your desktop.").to_string();
    let dir = windows_setup::libexec_dir().ok_or_else(error)?;
    let exe = std::env::current_exe().map_err(|_| error())?;
    let mut command = Command::new("systemd-run");
    command.args(["--user", "--collect", "--quiet", "--unit=monet-switch", "--property=Type=exec"]);
    for name in ["XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"] {
        if std::env::var_os(name).is_some() {
            command.arg(format!("--setenv={name}"));
        }
    }
    command.arg(dir.join("monet-leave")).arg(exe);
    if let Some(id) = game {
        command.args(["--game", id]);
    }
    if let Some(task) = task {
        command.args(["--task", task]);
    }
    if command.status().map_err(|_| error())?.success() { Ok(()) } else { Err(error()) }
}

fn doctor() -> Res<()> {
    let ok = |s: &str| println!("  ✓  {s}");
    let warn = |s: &str| println!("  !  {s}");
    let bad = |s: &str| println!("  ✗  {s}");
    println!("Monet {}\n", monet_core::VERSION);

    let Ok(efi) = efi() else {
        bad("This PC didn't start in UEFI mode. Monet needs UEFI.");
        return Ok(());
    };
    ok("UEFI firmware");

    match efi.get(GLOBAL_GUID, "SecureBoot") {
        Ok(v) if v.first() == Some(&1) => ok("Secure Boot is on"),
        Ok(_) => warn("Secure Boot is off. Some anti-cheat games (Valorant, Call of Duty, FACEIT) need it on."),
        Err(_) => warn("Couldn't read the Secure Boot state"),
    }

    let paths = trip_paths();
    let windows = trip::describe(&efi, &paths);
    for (entry, reach) in &windows {
        if *reach == boot::Reach::No {
            warn(&format!("Boot{:04X} is an old Windows entry that can't start. Monet skips it.", entry.number));
        }
    }
    match trip::choose(&efi, &paths) {
        Some(w) => ok(&format!("Windows found ({}, entry {:04X})", w.option.description, w.number)),
        None if windows.is_empty() => bad("Windows wasn't found. Install Windows on this PC first."),
        None => bad("None of the Windows boot entries can start. Choose Play and Monet makes a new one."),
    }
    if trip::firmware_skips_boot_next(&paths) {
        warn("This PC skips one-time starts, so Monet puts Windows first for each trip and back after.");
    }
    if let Ok(text) = fs::read_to_string(paths.notice()) {
        warn(text.trim());
    }

    match (boot::boot_current(&efi), boot::boot_order(&efi)) {
        (Ok(current), Ok(order)) if order.first() == Some(&current) => ok("Monet starts by default"),
        (Ok(_), Ok(_)) => warn("Another system starts by default. Run `monet make-default` to fix it."),
        _ => warn("Couldn't read the boot order"),
    }

    if efi.get(MONET_GUID, LAUNCH_VAR).is_ok() {
        warn("A Windows game launch is still waiting. It is ignored after 6 hours.");
    }

    match windows_setup_status() {
        Some(Outcome::Installed) => ok("Monet Bridge is installed in Windows"),
        Some(Outcome::Staged) => warn("Windows is ready. Open Windows once to finish setting up."),
        Some(Outcome::NotFound) => bad("Windows wasn't found when Monet looked for it."),
        Some(Outcome::NoPayload) => warn("This copy of Monet doesn't include the Windows files."),
        Some(Outcome::Pending) => warn("Windows installs itself at the next restart."),
        Some(Outcome::Waiting) => warn("Windows downloads and gets ready after you sign in to Monet."),
        Some(Outcome::Preparing) => warn("Windows is being downloaded and prepared."),
        Some(Outcome::DownloadFailed) => {
            bad("Windows couldn't be downloaded. Choose Windows in the app menu to try again.")
        }
        Some(Outcome::NoSpace) => bad("There isn't enough free space on the disk for Windows."),
        Some(Outcome::Failed) => {
            bad("Windows couldn't be prepared. See /var/log/monet-windows.log, or choose Windows to try again.")
        }
        Some(_) => warn(setup_notice().unwrap_or("Windows isn't set up yet.")),
        None => warn("Windows hasn't been set up yet. It happens at the next restart."),
    }

    match load_games() {
        Some(list) if !list.games.is_empty() => {
            ok(&format!("{} Windows games, updated {}", list.games.len(), ago(list.updated)))
        }
        _ => warn("No Windows games yet. They show up after Windows has started once with Monet Bridge."),
    }

    let enabled = Command::new("systemctl")
        .args(["is-enabled", "--quiet", "monet-sync.service"])
        .status()
        .map(|s| s.success())
        .unwrap_or(false);
    if enabled {
        ok("Games list syncs at startup");
    } else {
        warn("The games sync service isn't enabled. Run the Monet installer again.");
    }

    match fs::read_dir("/etc/polkit-1/rules.d")
        .and_then(|d| d.map(|e| e.map(|e| e.file_name())).collect::<std::io::Result<Vec<_>>>())
    {
        Ok(names) if names.iter().any(|n| n.to_string_lossy().contains("monet")) => {
            ok("Monet's password-free switching rule is installed");
        }
        Ok(_) => warn("Monet's switching rule wasn't found. Switching may ask for your password."),
        Err(e) if e.kind() == std::io::ErrorKind::PermissionDenied => {
            warn("Switching permissions could not be checked: the system rules are readable only by an administrator.");
        }
        Err(e) => warn(&format!("Switching permissions could not be checked: {e}")),
    }

    if let Ok(version) = fs::read_to_string("/proc/driver/nvidia/version") {
        let line = version.lines().next().unwrap_or("").to_string();
        let driver = line.split_whitespace().find(|w| w.chars().next().is_some_and(|c| c.is_ascii_digit()) && w.contains('.'));
        ok(&format!("NVIDIA driver {}", driver.unwrap_or("loaded")));
    }
    Ok(())
}

/// Adds every Windows game to the app menu, so it can be found by search.
fn shortcuts() -> Res<()> {
    let home = std::env::var_os("HOME").ok_or("HOME isn't set")?;
    let dir = PathBuf::from(home).join(".local/share/applications");
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let list = all_games();

    let mut wanted = Vec::new();
    for game in &list.games {
        let file = format!("monet-game-{}.desktop", game.id.replace(':', "-"));
        let entry = format!(
            "[Desktop Entry]\nType=Application\nName={}\nComment=Plays on Windows\nExec={} play {} --confirm\nIcon=monet-windows\nCategories=Game;\nX-Monet-Game={}\n",
            game.name.replace('\\', "\\\\"),
            exe.display(),
            game.id,
            game.id
        );
        let path = dir.join(&file);
        if fs::read_to_string(&path).ok().as_deref() != Some(entry.as_str()) {
            fs::write(&path, entry).map_err(|e| e.to_string())?;
        }
        wanted.push(file);
    }

    for entry in fs::read_dir(&dir).map_err(|e| e.to_string())?.filter_map(|e| e.ok()) {
        let name = entry.file_name().to_string_lossy().into_owned();
        if name.starts_with("monet-game-") && name.ends_with(".desktop") && !wanted.contains(&name) {
            let _ = fs::remove_file(entry.path());
        }
    }
    Ok(())
}

// ---------------------------------------------------------------- helpers (root)

fn is_root() -> bool {
    // SAFETY: geteuid has no preconditions.
    unsafe { libc::geteuid() == 0 }
}

/// Runs an administrative command through the system's authentication agent.
fn elevate(args: &[&str]) -> Res<()> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    if is_root() {
        let status = Command::new(&exe).args(args).status().map_err(|e| e.to_string())?;
        return if status.success() { Ok(()) } else { Err(String::new()) };
    }
    let err = Command::new("pkexec").arg(&exe).args(args).exec();
    Err(format!("Couldn't get permission to switch: {err}"))
}

fn require_root() -> Res<()> {
    if is_root() {
        Ok(())
    } else {
        Err("This needs to run as root.".into())
    }
}

fn helper_switch(game: Option<String>, task: Option<String>, checkpoint: Option<String>, guarded: bool) -> Res<()> {
    require_root()?;
    if !guarded {
        return Err("Start the switch with `monet windows` or `monet play` so apps can save their work.".into());
    }
    if checkpoint.as_deref().is_some_and(|id| !trip::valid_checkpoint(id)) {
        return Err("Invalid return checkpoint.".into());
    }
    // Reject invalid data before touching Windows files or firmware entries.
    LaunchRequest::new(game.clone(), 0, 0)
        .and_then(|request| request.with_task(task.clone()))
        .map_err(|error| error.to_string())?;
    // Boot variables need root, but reboot checks must run as the desktop user.
    // Otherwise systemctl mistakes that user's own session for another user.
    let mut restart = desktop_restart_command()?;
    let boot = boot_id()?;
    // Windows is shut down right now, the safest moment to prepare it.
    if !windows_setup_status().is_some_and(Outcome::is_done) {
        let _ = helper_stage_windows(false);
    }
    let paths = trip_paths();
    let mut efi = efi()?;
    let current = boot::boot_current(&efi)
        .map_err(|e| format!("Couldn't tell which boot entry Monet started from: {e}"))?;
    let windows = match trip::choose(&efi, &paths) {
        Some(w) => w,
        None => {
            // The PC lost Windows' entry, or only has dead ones: make one
            // from Windows' boot manager on the EFI partition.
            match trip::add_windows_entry(&mut efi, current) {
                Ok(true) => trip::log(&paths, now(), "added a Windows Boot Manager entry"),
                Ok(false) => {}
                Err(e) => trip::log(&paths, now(), &format!("couldn't add a Windows entry: {e}")),
            }
            trip::choose(&efi, &paths)
                .ok_or(t!("Windows wasn't found on this PC. Install Windows first, then try again."))?
        }
    };
    if current == windows.number {
        return Err(t!("Monet seems to have started from the Windows entry, which shouldn't happen.").into());
    }

    // A Windows that's still finishing its own setup restarts on the way, and
    // some firmware ignores one-time starts: then Windows goes first in the
    // boot order too, and Monet Bridge (or Monet's next start) puts Monet back.
    let installed = windows_setup_status() == Some(Outcome::Installed);
    let method = if installed && !trip::firmware_skips_boot_next(&paths) { Method::Once } else { Method::First };

    // Windows' clock in Monet's time zone (when Windows has a name for it).
    let zone = windows_setup::libexec_dir()
        .and_then(|dir| Command::new(dir.join("monet-prepare-windows")).arg("--windows-zone").output().ok())
        .map(|out| String::from_utf8_lossy(&out.stdout).trim().to_string())
        .filter(|zone| !zone.is_empty());
    // No launch request or boot target exists while apps can still veto. If the
    // desktop worker cancels or dies, EOF leaves the next boot unarmed.
    await_saved_apps(&mut std::io::stdin().lock(), &mut std::io::stdout())?;
    let request = LaunchRequest::new(game, current, now())
        .and_then(|r| r.with_task(task))
        .map(|r| r.with_zone(zone))
        .map_err(|e| e.to_string())?;
    request::write(&mut efi, &request).map_err(|e| format!("Couldn't save the game request: {e}"))?;
    let undo = |efi: &mut EfiVarFs| trip::cancel_switch(efi, &paths, current);
    if let Err(e) = boot::set_boot_next(&mut efi, windows.number) {
        undo(&mut efi)?;
        return Err(format!("Couldn't set Windows to start next: {e}"));
    }
    if method == Method::First {
        if let Err(e) = trip::put_windows_first(&mut efi, windows.number) {
            undo(&mut efi)?;
            return Err(format!("Couldn't put Windows first: {e}"));
        }
    }
    // Make sure the firmware really has both before restarting.
    let next_ok = matches!(boot::boot_next(&efi), Ok(Some(n)) if n == windows.number);
    if !next_ok || efi.get(MONET_GUID, LAUNCH_VAR).is_err() {
        undo(&mut efi)?;
        trip::log(&paths, now(), &format!("the firmware didn't keep the switch: {}", trip::snapshot(&efi)));
        return Err(
            t!("This PC's firmware didn't keep the switch to Windows. Restart and choose Windows in the PC's boot menu.").into(),
        );
    }

    let trip = Trip { created: now(), entry: windows.number, monet: current, method, checkpoint, boot };
    if let Err(e) = trip::save(&paths, &trip) {
        undo(&mut efi)?;
        return Err(e);
    }
    trip::log(
        &paths,
        now(),
        &format!(
            "to Boot{:04X} ({method:?}) for {}; Monet {}; {}",
            windows.number,
            request.game.as_deref().or(request.task.as_deref()).unwrap_or("Windows"),
            monet_core::VERSION,
            trip::snapshot(&efi)
        ),
    );

    if std::env::var_os("MONET_NO_REBOOT").is_some() {
        println!("Windows starts on the next restart.");
        return Ok(());
    }
    // Through the firmware: a soft reboot or kexec would skip BootNext.
    let status = restart.status();
    if status.is_ok_and(|status| status.success()) {
        Ok(())
    } else {
        undo(&mut efi)?;
        Err(t!("The restart was blocked. The switch to Windows was cancelled. Save your work and try again.").into())
    }
}

fn restart_command_for(user: &str) -> Command {
    // Run in the existing desktop user manager. Merely dropping UID with
    // runuser creates an inactive session and can trigger a second password
    // prompt after apps have closed. Keep all native shutdown safety checks.
    let mut command = Command::new("systemd-run");
    command.args(["--user", &format!("--machine={user}@.host"), "--wait", "--pipe", "--quiet", "--collect",
        "--setenv=SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT=1", "--setenv=SYSTEMCTL_SKIP_AUTO_KEXEC=1",
        "systemctl", "--check-inhibitors=yes", "reboot"]);
    command
}

fn desktop_restart_command() -> Res<Command> {
    let uid = std::env::var("PKEXEC_UID").ok().and_then(|value| value.parse::<u32>().ok())
        .filter(|uid| *uid != 0)
        .ok_or_else(|| t!("Monet couldn't identify your desktop account. Start Windows from your desktop and try again.").to_string())?;
    // SAFETY: getpwuid returns a libc-owned record; copy its name immediately,
    // before any other account lookup. This command-line helper is single-threaded.
    let user = unsafe {
        let entry = libc::getpwuid(uid);
        if entry.is_null() || (*entry).pw_name.is_null() {
            return Err(t!("Your desktop account could not be found. The switch was cancelled.").into());
        }
        CStr::from_ptr((*entry).pw_name).to_str().map_err(|e| e.to_string())?.to_owned()
    };
    Ok(restart_command_for(&user))
}

fn await_saved_apps(input: &mut impl BufRead, output: &mut impl Write) -> Res<()> {
    writeln!(output, "MONET-SWITCH-READY").and_then(|_| output.flush()).map_err(|e| e.to_string())?;
    let mut answer = String::new();
    std::io::Read::take(input, 32).read_line(&mut answer).map_err(|e| e.to_string())?;
    if answer == "continue\n" {
        Ok(())
    } else {
        Err(t!("The switch to Windows was cancelled.").into())
    }
}

/// At Monet's start (monet-sync.service): if a trip to Windows just came
/// back without Windows, say why, tidy up, and try another way next time.
fn helper_check_switch() -> Res<()> {
    require_root()?;
    let Ok(mut efi) = EfiVarFs::open() else { return Ok(()) };
    let paths = trip_paths();
    let setup_done = windows_setup_status() == Some(Outcome::Installed);
    if let Some(notice) = trip::check_after_boot(&mut efi, &paths, now(), setup_done, &boot_id()?) {
        println!("{notice}");
    }
    // Windows' boot manager is on an EFI partition but no entry can start it
    // (bcdboot didn't add one, or only dead ones are left): add one, so Play
    // works. Monet stays first.
    if trip::choose(&efi, &paths).is_none() {
        if let Ok(current) = boot::boot_current(&efi) {
            match trip::add_windows_entry(&mut efi, current) {
                Ok(true) => trip::log(&paths, now(), "added a Windows Boot Manager entry at startup"),
                Ok(false) => {}
                Err(e) => trip::log(&paths, now(), &format!("couldn't add a Windows entry at startup: {e}")),
            }
        }
    }
    Ok(())
}

fn helper_sync() -> Res<()> {
    require_root()?;
    let Some(list) = esp::find_games_list() else {
        return Ok(());
    };
    let dir = state_dir();
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let tmp = dir.join(".games.json.tmp");
    fs::write(&tmp, list.to_json()).map_err(|e| e.to_string())?;
    fs::rename(&tmp, games_cache()).map_err(|e| e.to_string())?;
    save_windows_setup_status(Outcome::Installed);
    remove_setup_boot_entry();
    println!("Synced {} Windows games.", list.games.len());
    Ok(())
}

fn helper_stage_windows(unlock_saved: bool) -> Res<Outcome> {
    require_root()?;
    let inventory = if unlock_saved { windows_setup::boot_inventory() } else { None };
    if let Some(done) = windows_setup_status().filter(|o| o.is_done()) {
        if done == Outcome::Installed {
            refresh_bridge_updater(inventory);
        }
        return Ok(done);
    }
    let outcome = windows_setup::stage(windows_setup::payload_dir().as_deref(), inventory)?;
    // Before Monet's own Windows install has run, its partition is empty.
    let fresh = windows_setup_status().is_some_and(Outcome::is_fresh_install);
    if !(fresh && outcome == Outcome::NotFound) {
        save_windows_setup_status(outcome);
    }
    println!(
        "{}",
        match outcome {
            Outcome::Staged => "Windows is ready. Monet Bridge installs the next time Windows starts.",
            Outcome::Installed => "Monet Bridge is already installed in Windows.",
            Outcome::NotFound => "Windows wasn't found on this PC.",
            Outcome::NoPayload => "This copy of Monet doesn't include the Windows files.",
            Outcome::BitLocker | Outcome::Hibernated => setup_notice().unwrap_or_default(),
            _ => "",
        }
    );
    Ok(outcome)
}

/// An installed Bridge from 0.9.8 or earlier can't see numbered updates: give it
/// Monet's updater once, so Windows can update the rest of Bridge itself.
fn refresh_bridge_updater(inventory: Option<Vec<windows_setup::Volume>>) {
    let marker = state_dir().join("windows-updater-current");
    if marker.exists() {
        return;
    }
    match windows_setup::refresh_updater(windows_setup::payload_dir().as_deref(), inventory) {
        Ok(windows_setup::Updater::NotFound) => {}
        Ok(found) => {
            if found == windows_setup::Updater::Refreshed {
                println!("Monet Bridge's updater in Windows is up to date again.");
            }
            let _ = fs::write(&marker, "");
        }
        Err(e) => eprintln!("Monet Bridge's updater couldn't be refreshed yet: {e}"),
    }
}

/// Removes the one-time "Monet Windows Setup" boot entry after Windows is in.
fn remove_setup_boot_entry() {
    let Ok(mut efi) = EfiVarFs::open() else { return };
    let entries = boot::list_entries(&efi).unwrap_or_default();
    for entry in entries.iter().filter(|e| e.option.description == "Monet Windows Setup") {
        let mut order = boot::boot_order(&efi).unwrap_or_default();
        order.retain(|n| *n != entry.number);
        let _ = efi.set(GLOBAL_GUID, "BootOrder", &monet_core::efi::write_u16_list(&order), monet_core::efi::ATTR_DEFAULT);
        let _ = efi.delete(GLOBAL_GUID, &monet_core::efi::boot_var_name(entry.number));
    }
}

/// Runs the Windows download and setup (the "Monet and Windows" install).
fn helper_prepare_windows(iso: Option<String>) -> Res<()> {
    require_root()?;
    let script = windows_setup::libexec_dir()
        .map(|d| d.join("monet-prepare-windows"))
        .filter(|p| p.is_file())
        .ok_or(t!("This copy of Monet can't install Windows by itself."))?;
    let mut cmd = Command::new(script);
    if let Some(iso) = iso {
        cmd.args(["--iso", &iso]);
    }
    let status = cmd.status().map_err(|e| e.to_string())?;
    if status.success() {
        Ok(())
    } else {
        Err(String::new())
    }
}

fn helper_start_windows_setup(guid: &str, zone: &str) -> Res<()> {
    require_root()?;
    let mut efi = efi()?;
    let paths = trip_paths();
    let current = boot::boot_current(&efi).map_err(|e| e.to_string())?;
    if !boot::list_entries(&efi).map_err(|e| e.to_string())?.iter()
        .any(|entry| entry.number == current && entry.option.is_active() && entry.is_other_os())
    {
        return Err("Couldn't identify the running Monet boot entry.".into());
    }
    let windows = trip::setup_entry(&efi, guid)?;
    let trip = Trip { created: now(), entry: windows, monet: current, method: Method::First,
        checkpoint: None, boot: boot_id()? };
    trip::arm_setup(&mut efi, &paths, &trip, zone)?;

    // Runs during startup, before user sessions. A firmware restart is required.
    let restart = Command::new("systemctl")
        .env("SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT", "1")
        .env("SYSTEMCTL_SKIP_AUTO_KEXEC", "1")
        .args(["--no-wall", "reboot"]).status();
    if restart.is_ok_and(|status| status.success()) {
        return Ok(());
    }
    trip::cancel_setup(&mut efi, &paths, current)?;
    Err("Couldn't restart to finish Windows setup. Open Play on Windows to continue.".into())
}

/// When Monet's own Windows install didn't finish: try again, from a file
/// in Downloads if there is one, then restart into the Windows install.
/// "Monet and Windows": right after the first sign-in, Windows downloads with
/// its progress showing, then Monet asks to restart and install it. (The
/// installer used to do this silently at its very end.)
fn first_run_windows() -> Res<()> {
    if windows_setup_status() != Some(Outcome::Waiting) {
        return Ok(());
    }
    finish_windows_setup(false)
}

/// Downloads Windows and gets it ready to install itself, showing progress.
/// `ask_first`: ask before starting (the app menu); after the first sign-in
/// it was already chosen in the installer. Restarting is always asked.
fn finish_windows_setup(ask_first: bool) -> Res<()> {
    let iso = downloaded_windows_iso();
    let question = match &iso {
        Some(p) => say(
            t!("Monet can install Windows from %1. Your PC restarts and Windows installs itself."),
            &[p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default().as_str()],
        ),
        None => t!("Windows isn't installed yet. Monet downloads it from Microsoft (about 7 GB) and installs it. \
                 This takes about 30 minutes.")
        .to_string(),
    };
    if ask_first && !ask(t!("Set up Windows?"), &question, t!("Set Up")) {
        return Ok(());
    }
    if !ask_first {
        let title = say(t!("Getting Windows ready for your games"), &[]);
        let text = say(
            if iso.is_some() {
                t!("You can keep using Monet while Windows is prepared. Monet asks before restarting.")
            } else {
                t!("Monet is downloading Windows (about 7 GB). You can keep using your PC; Monet asks before it restarts.")
            },
            &[],
        );
        let _ = Command::new("notify-send")
            .args(["--app-name=Monet", "--icon=monet-windows", title.as_str(), text.as_str()])
            .status();
    }
    let mut args = vec!["helper".to_string(), "prepare-windows".to_string()];
    if let Some(p) = &iso {
        args.extend(["--iso".to_string(), p.display().to_string()]);
    }
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let mut child = if is_root() {
        Command::new(&exe).args(&args).spawn()
    } else {
        Command::new("pkexec").arg(&exe).args(&args).spawn()
    }
    .map_err(|e| e.to_string())?;
    let code = show_progress_while(&mut child);
    // pkexec says 126 when the password prompt was dismissed: the person chose not to.
    if code == Some(126) && !is_root() {
        return Ok(());
    }
    let reason = fs::read_to_string(WINDOWS_PROGRESS).ok().and_then(|p| stop_reason(&p));
    match windows_setup_status() {
        Some(Outcome::Staged | Outcome::Installed) if code == Some(0) => Ok(()),
        Some(Outcome::Pending) if code == Some(0) => {
            if ask(
                t!("Windows is ready"),
                t!("Restart now to install Windows? It takes about 10 minutes, then you're back in Monet."),
                t!("Restart"),
            ) {
                // Windows Setup needs the firmware to process BootNext.
                let reboot = Command::new("systemctl")
                    .env("SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT", "1")
                    .env("SYSTEMCTL_SKIP_AUTO_KEXEC", "1")
                    .args(["--check-inhibitors=yes", "reboot"])
                    .status();
                if !reboot.is_ok_and(|status| status.success()) {
                    return Err(t!("The restart was blocked. Save your work, then choose Restart and install in Play on Windows.").into());
                }
            }
            Ok(())
        }
        Some(Outcome::DownloadFailed) => {
            let reason = reason.as_deref().unwrap_or(t!("Windows setup stopped before it could use the installation media"));
            let reason = capitalized(&say(reason, &[]));
            let help = say(t!("Open Play on Windows to retry the download or choose a Windows 11 ISO."), &[]);
            if ask(t!("Windows setup stopped"), &format!("{reason}.\n\n{help}"), t!("Open Settings")) {
                let Some(dir) = windows_setup::libexec_dir() else { return Ok(()); };
                let _ = Command::new(dir.join("monet-quick")).args(["open", "windows"]).status();
            }
            Ok(())
        }
        // What went wrong in plain words; the helper's own account behind Details.
        Some(Outcome::NoSpace) => Err(format!(
            "{}. {}\n\n{}",
            capitalized(&say(reason.as_deref().unwrap_or(t!("there isn't enough free space for Windows")), &[])),
            say(t!("Windows needs about 72 GB of the disk to itself, and 16 GB free in Monet while it downloads."), &[]),
            windows_log_tail()
        )),
        _ => Err(format!(
            "{}\n\n{}",
            say(t!("Windows couldn't be set up this time. Choose Windows in the app menu to try again."), &[]),
            reason.map(|r| capitalized(&r) + ".\n\n").unwrap_or_default() + &windows_log_tail()
        )),
    }
}

/// Where the Windows helper says how far it is: "PERCENT<tab>WHAT IT'S DOING".
const WINDOWS_PROGRESS: &str = "/run/monet/windows-progress";

/// Why the Windows helper stopped, in its own words: when it gives up it leaves
/// "0<tab>there isn't enough free space ..." where its progress was.
fn stop_reason(progress: &str) -> Option<String> {
    let (percent, text) = progress.trim().split_once('\t')?;
    (percent == "0" && text != "Getting Windows ready").then(|| text.to_string())
}

fn capitalized(text: &str) -> String {
    let mut chars = text.chars();
    chars.next().map(|c| c.to_uppercase().chain(chars).collect()).unwrap_or_default()
}

/// The end of the Windows helper's log, for a dialog's Details.
fn windows_log_tail() -> String {
    let log = fs::read_to_string("/var/log/monet-windows.log").unwrap_or_default();
    let lines: Vec<&str> = log.lines().collect();
    lines[lines.len().saturating_sub(12)..].join("\n")
}

/// Use the same Windows media suggestion as Play on Windows in Settings.
fn downloaded_windows_iso() -> Option<PathBuf> {
    let helper = windows_setup::libexec_dir()?.join("monet-quick");
    let output = Command::new(helper).arg("windows-setup-iso").output().ok()?;
    if !output.status.success() {
        return None;
    }
    serde_json::from_slice::<Option<PathBuf>>(&output.stdout)
        .ok()?
        .filter(|path| path.is_absolute())
}

/// Shows a progress dialog fed by the setup script until it finishes, and
/// gives back how it ended (its exit code).
fn show_progress_while(child: &mut std::process::Child) -> Option<i32> {
    let first = say(t!("Getting Windows ready"), &[]);
    let dialog = Command::new("kdialog")
        .args(["--title", "Monet", "--progressbar", first.as_str(), "100"])
        .output()
        .ok()
        .map(|o| String::from_utf8_lossy(&o.stdout).split_whitespace().map(String::from).collect::<Vec<_>>())
        .filter(|parts| parts.len() == 2);
    let qdbus = ["qdbus6", "qdbus-qt6", "qdbus"].into_iter().find(|c| has(c));
    // The label as the helper wrote it, and as it's shown: said again only when it changes.
    let mut shown = (String::new(), String::new());
    loop {
        if let Ok(Some(status)) = child.try_wait() {
            if let (Some(d), Some(q)) = (&dialog, qdbus) {
                let _ = Command::new(q).args([&d[0], &d[1], "close"]).status();
            }
            return status.code();
        }
        if let (Some(d), Some(q), Ok(text)) = (&dialog, qdbus, fs::read_to_string(WINDOWS_PROGRESS)) {
            if let Some((pct, label)) = text.trim().split_once('\t') {
                // "TEXT<tab>VALUE...": TEXT in the person's language, its %1... filled in.
                if label != shown.0 {
                    let mut parts = label.split('\t');
                    let words = parts.next().unwrap_or_default();
                    let values: Vec<&str> = parts.collect();
                    shown = (label.to_string(), say(words, &values));
                }
                let _ = Command::new(q).args([&d[0], &d[1], "Set", "", "value", pct]).status();
                let _ = Command::new(q).args([&d[0], &d[1], "setLabelText", shown.1.as_str()]).status();
            }
        }
        std::thread::sleep(std::time::Duration::from_secs(2));
    }
}

/// What `monet update --check` found.
#[derive(Debug, PartialEq, Eq)]
struct UpdateCheck {
    /// A newer Monet is waiting to be downloaded.
    system: bool,
    /// Its version, when the image says.
    version: Option<String>,
    /// How many apps have updates.
    apps: usize,
    /// An app remote can fail without hiding an available OS update.
    app_error: Option<String>,
}

/// Reads `bootc upgrade --check`: "Update available for: ..." with an
/// optional "  Version: ..." line, or "No changes in: ...".
fn parse_bootc_check(out: &str) -> Option<(bool, Option<String>)> {
    if out.contains("No changes in") {
        return Some((false, None));
    }
    if !out.contains("Update available") {
        return None;
    }
    let version = out
        .lines()
        .find_map(|l| l.trim().strip_prefix("Version:"))
        .map(|v| v.trim().to_string())
        .filter(|v| !v.is_empty());
    Some((true, version))
}

// Keep the real cause in the final line: Settings displays that line. Registry,
// signature, disk-space and deployment errors are not necessarily network errors.
fn update_error(summary: &str, output: &std::process::Output) -> String {
    let stderr = String::from_utf8_lossy(&output.stderr);
    let stdout = String::from_utf8_lossy(&output.stdout);
    let detail = if stderr.trim().is_empty() { &stdout } else { &stderr };
    let detail = detail.split_whitespace().collect::<Vec<_>>().join(" ");
    if detail.is_empty() { summary.into() }
    else {
        // The final diagnostic follows progress/warnings, so retain the tail.
        let tail: Vec<char> = detail.chars().rev().take(2000).collect();
        format!("{summary} {}", tail.into_iter().rev().collect::<String>())
    }
}

fn update_lock() -> Res<fs::File> {
    use std::os::fd::AsRawFd;
    use std::os::unix::fs::OpenOptionsExt;
    fs::create_dir_all(state_dir()).map_err(|e| e.to_string())?;
    let file = fs::OpenOptions::new().write(true).create(true).truncate(false)
        .mode(0o600).custom_flags(libc::O_NOFOLLOW | libc::O_CLOEXEC)
        .open(state_dir().join("update.lock")).map_err(|e| e.to_string())?;
    // The descriptor releases the lock on success, error, or process death.
    if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
        let error = std::io::Error::last_os_error();
        return Err(if error.kind() == std::io::ErrorKind::WouldBlock {
            "Another Monet update is running. Wait for it to finish, then try again.".into()
        } else { format!("Couldn't lock the updater: {error}") });
    }
    Ok(file)
}

/// `beta`: with `check`, look for a beta too; without, install one (the newest, or `wanted`).
fn inhibited_update(check: bool, json: bool, inhibited: bool, beta: bool, wanted: Option<&str>) -> Res<()> {
    require_root()?;
    if wanted.is_some_and(|tag| beta::Beta::parse(tag).is_none()) {
        return Err("That isn't one of Monet's betas.".into());
    }
    if check || inhibited {
        return if beta && !check { helper_install_beta(wanted) } else { helper_update(check, json, beta) };
    }
    // One inhibitor spans the OS and app transactions, for both the timer and
    // manual CLI. Never use --apply: only the person chooses when to restart.
    let mut command = Command::new("systemd-inhibit");
    command.args(["--what=sleep", "--mode=block", "--who=Monet", "--why=Installing updates", "--"])
        .arg(std::env::current_exe().map_err(|e| e.to_string())?)
        .args(["helper", "update", "--inhibited"]);
    if beta {
        command.arg("--beta").args(wanted);
    }
    let status = command.status().map_err(|e| format!("Couldn't keep the PC awake for the update: {e}"))?;
    if status.success() { Ok(()) } else { Err(String::new()) }
}

/// Counts the apps in `flatpak remote-ls --updates --columns=application`.
fn count_app_updates(out: &str) -> usize {
    out.lines().filter(|l| !l.trim().is_empty() && !l.starts_with("Application")).count()
}

fn update_is_staged(bootc: bool) -> Option<bool> {
    let (program, command) = if bootc { ("bootc", "status") } else { ("rpm-ostree", "status") };
    let result = Command::new(program).args([command, "--json"]).output().ok()?;
    if !result.status.success() {
        return None;
    }
    let data: serde_json::Value = serde_json::from_slice(&result.stdout).ok()?;
    if bootc {
        let deployments = data.get("status")?;
        return Some(deployments.get("staged").is_some_and(serde_json::Value::is_object));
    }
    let deployments = data.get("deployments")?.as_array()?;
    Some(deployments.iter().any(|entry| entry.get("staged").and_then(serde_json::Value::as_bool) == Some(true)))
}

// ------------------------------------------------- betas (beta.rs)

/// The Monet this PC starts next, from rpm-ostree, which reads it on bootc's systems too.
fn followed_image() -> Option<beta::Image> {
    let out = Command::new("rpm-ostree").args(["status", "--json"]).env("LC_ALL", "C").output().ok()?;
    if !out.status.success() {
        return None;
    }
    beta::next_image(&serde_json::from_slice(&out.stdout).ok()?)
}

/// The beta this PC is on (or starts at the next restart), if it's one of Monet's.
fn followed_beta() -> Option<(beta::Image, beta::Beta)> {
    let image = followed_image()?;
    let beta = image.beta()?;
    Some((image, beta))
}

/// What the registry says of an image; None when it has no such image.
fn inspect(image: &str, tags: bool) -> Res<Option<beta::Inspected>> {
    let mut command = Command::new("skopeo");
    command.args(["--command-timeout", "120s", "inspect"]);
    if !tags {
        command.arg("--no-tags");
    }
    let out = command.arg(format!("docker://{image}")).env("LC_ALL", "C").output()
        .map_err(|e| format!("Monet couldn't look for a new version. {e}"))?;
    if !out.status.success() {
        if String::from_utf8_lossy(&out.stderr).to_lowercase().contains("manifest unknown") {
            return Ok(None);
        }
        return Err(update_error("Monet couldn't look for a new version.", &out));
    }
    beta::parse_inspect(&out.stdout).map(Some).ok_or_else(|| "The download server's answer wasn't understood.".into())
}

/// The update that didn't start on this PC, so it went back (monet-boot's note).
fn went_back_digest() -> Option<String> {
    let note: serde_json::Value = serde_json::from_slice(&fs::read(state_dir().join("went-back.json")).ok()?).ok()?;
    note.get("digest")?.as_str().map(str::to_string)
}

/// For a PC on a beta: the release it moves to, once that's the beta's version or newer.
fn release_after_beta(image: &beta::Image, on: &beta::Beta) -> Res<Option<beta::Inspected>> {
    let Some(latest) = inspect(&format!("{}:latest", image.update_repository()), false)? else {
        return Ok(None);
    };
    Ok(beta::leaves_beta(on, &latest, went_back_digest().as_deref()).then_some(latest))
}

/// The newest beta that's fully out (`:beta` points at it) and newer than `image`.
fn newest_beta(image: &beta::Image) -> Res<Option<beta::Beta>> {
    if !image.official() {
        return Ok(None);
    }
    let Some(rolling) = inspect(&format!("{}:beta", image.update_repository()), true)? else {
        return Ok(None);
    };
    // One still being published has its own tag but isn't :beta yet: the one before is.
    let newer = beta::betas(&rolling.tags).into_iter().filter(|b| image.older_than(b, monet_core::VERSION));
    for candidate in newer.take(3) {
        let found = inspect(&format!("{}:{}", image.update_repository(), candidate.tag()), false)?;
        if found.is_some_and(|found| found.digest == rolling.digest) {
            return Ok(Some(candidate));
        }
    }
    Ok(None)
}

/// Moves this PC to another tag of its image, checked against Monet's key like every update.
fn switch_command(bootc: bool, image: &str) -> Command {
    let mut command;
    if bootc {
        command = Command::new("bootc");
        command.args(["switch", "--enforce-container-sigpolicy", image]);
    } else {
        command = Command::new("rpm-ostree");
        command.args(["rebase", &format!("ostree-image-signed:docker://{image}")]);
    }
    command.env("LC_ALL", "C");
    command
}

/// Installs a beta, only ever when someone chose it (Settings → Updates → Install beta, or
/// `monet update --beta`). The PC then follows that beta's own tag, which never moves, so the
/// daily update brings no other beta, and moves back to the release once that's out.
fn helper_install_beta(wanted: Option<&str>) -> Res<()> {
    require_root()?;
    let _lock = update_lock()?;
    require_update_selection()?;
    let image = followed_image().filter(beta::Image::official)
        .ok_or("Betas come only for Monet's own system images.")?;
    let offered = newest_beta(&image)?.ok_or("There's no newer beta right now.")?;
    if wanted.is_some_and(|tag| tag != offered.tag()) {
        return Err("The beta on offer has changed. Check for updates again.".into());
    }
    progress(&format!("Downloading Monet {} beta {}…", offered.version, offered.number));
    let output = switch_command(has("bootc"), &format!("{}:{}", image.update_repository(), offered.tag()))
        .output().map_err(|e| e.to_string())?;
    if !output.status.success() {
        return Err(update_error("The beta didn't install.", &output));
    }
    progress("Done. Restart your PC to use the beta.");
    Ok(())
}

fn check_for_updates() -> Res<UpdateCheck> {
    let (system, version) = if let Some((image, on)) = followed_beta() {
        // On a beta: only the release of its version, or a newer one, is an update.
        match release_after_beta(&image, &on)? {
            Some(latest) => (true, latest.version),
            None => (false, None),
        }
    } else if has("bootc") {
        let out = Command::new("bootc").args(["upgrade", "--check"]).env("LC_ALL", "C")
            .output().map_err(|e| e.to_string())?;
        if !out.status.success() {
            return Err(update_error("Monet couldn't check for system updates.", &out));
        }
        let report = format!("{}\n{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
        parse_bootc_check(&report).ok_or("The system updater returned an unrecognized update report.")?
    } else {
        // rpm-ostree says 77 when there's nothing new.
        let output = Command::new("rpm-ostree").args(["upgrade", "--check"]).env("LC_ALL", "C")
            .output().map_err(|e| e.to_string())?;
        match output.status.code() {
            Some(0) => (true, None),
            Some(77) => (false, None),
            _ => return Err(update_error("Monet couldn't check for system updates.", &output)),
        }
    };
    let mut app_error = None;
    let apps = if has("flatpak") {
        let failed = "App updates couldn't be checked.";
        let result = Command::new("flatpak")
            .args(["remote-ls", "--updates", "--columns=application"])
            .env("LC_ALL", "C")
            .output();
        match result {
            Ok(out) if out.status.success() => count_app_updates(&String::from_utf8_lossy(&out.stdout)),
            result => {
                let error = match result {
                    Ok(out) => update_error(failed, &out),
                    Err(error) => format!("{failed} {error}"),
                };
                if !system { return Err(error); }
                app_error = Some(error);
                0
            }
        }
    } else {
        0
    };
    Ok(UpdateCheck { system, version, apps, app_error })
}

/// Where turning automatic updates off is kept: monet-update.service doesn't
/// run while it's there (ConditionPathExists=!).
const AUTO_UPDATES_OFF: &str = "auto-updates-off";

/// Automatic updates, on unless turned off: Settings → Updates or `monet auto-updates`.
fn helper_auto_updates(on: bool) -> Res<()> {
    require_root()?;
    let path = state_dir().join(AUTO_UPDATES_OFF);
    if on {
        if !Command::new("systemctl").args(["enable", "--now", "monet-update.timer"])
            .status().is_ok_and(|status| status.success()) {
            return Err("Monet couldn't start automatic updates.".into());
        }
        if let Err(e) = fs::remove_file(&path) {
            if e.kind() != std::io::ErrorKind::NotFound {
                return Err(e.to_string());
            }
        }
        println!("Monet and your apps update by themselves.");
    } else {
        fs::create_dir_all(state_dir()).map_err(|e| e.to_string())?;
        fs::write(&path, "off\n").map_err(|e| e.to_string())?;
        println!("Monet updates only when you ask, in Settings → Updates.");
    }
    Ok(())
}

/// The Monet from before the last update starts at the next restart (bootc keeps
/// it, as the start menu's second entry): Settings → Updates → Go back.
fn helper_rollback() -> Res<()> {
    require_root()?;
    let _lock = update_lock()?;
    rollback::queue(has("bootc"), |program, args| {
        Command::new(program).args(args).env("LC_ALL", "C").output()
            .map_err(|e| format!("Couldn't choose the previous Monet: {e}"))
    })?;
    println!("The Monet from before starts the next time you restart.");
    Ok(())
}

fn require_update_selection() -> Res<()> {
    rollback::require_running_default(|program, args| {
        Command::new(program).args(args).env("LC_ALL", "C").output()
            .map_err(|e| format!("Couldn't read the saved systems: {e}"))
    })
}

/// Looks for updates, or installs them: when someone asks (Settings → Updates,
/// `monet update`), and daily by itself unless that's turned off (monet-update.timer).
fn helper_update(check: bool, json: bool, beta: bool) -> Res<()> {
    require_root()?;
    let _lock = update_lock()?;
    if check {
        let found = check_for_updates()?;
        // A beta, for whoever asked to see them: looked for after the release, and a beta
        // that can't be looked for never hides what the check found.
        let offered = beta.then(|| followed_image().map_or(Ok(None), |image| newest_beta(&image)));
        if json {
            let mut value = serde_json::json!({ "system": found.system, "version": found.version,
                "apps": found.apps, "message": found.app_error });
            if let Some(offered) = &offered {
                value["beta"] = match offered {
                    Ok(Some(b)) => serde_json::json!({ "version": b.version, "number": b.number,
                        "tag": b.tag(), "notes": b.notes() }),
                    _ => serde_json::Value::Null,
                };
                value["betaMessage"] = offered.as_ref().err().map_or(serde_json::Value::Null, |e| e.as_str().into());
            }
            println!("{value}");
        } else {
            if !found.system && found.apps == 0 {
                println!("Monet and your apps are up to date.");
            } else {
                if found.system {
                    println!("A new version of Monet is ready to install.");
                }
                if found.apps > 0 {
                    println!("{} app update{} ready to install.", found.apps, if found.apps == 1 { " is" } else { "s are" });
                }
                println!("Run `monet update` to install.");
                if let Some(error) = found.app_error { eprintln!("{error}"); }
            }
            match offered {
                Some(Ok(Some(b))) => println!("Monet {} beta {} is out to try. Run `monet update --beta` to install it.",
                    b.version, b.number),
                Some(Ok(None)) => println!("There's no newer beta right now."),
                Some(Err(error)) => eprintln!("{error}"),
                None => {}
            }
        }
        return Ok(());
    }

    require_update_selection()?;
    progress("Downloading the newest Monet…");
    let bootc = has("bootc");
    let output = match followed_beta() {
        // On a beta: its release (or a newer one) once that's out. Until then the beta
        // stays, and only Install beta brings another.
        Some((image, on)) => release_after_beta(&image, &on)?
            .map(|_| switch_command(bootc, &format!("{}:latest", image.update_repository())).output()),
        None => Some(if bootc {
            Command::new("bootc").arg("upgrade").env("LC_ALL", "C").output()
        } else {
            Command::new("rpm-ostree").arg("upgrade").env("LC_ALL", "C").output()
        }),
    };
    if let Some(output) = output {
        let output = output.map_err(|e| e.to_string())?;
        if !output.status.success() {
            return Err(update_error("The system update didn't finish.", &output));
        }
    }
    let staged = update_is_staged(bootc);
    if has("flatpak") {
        progress("Updating your apps…");
        // Apps that fail to update keep working as they are.
        let failed = if staged == Some(true) {
            "Some apps couldn't update. Restart to apply the downloaded system update, then try the apps again."
        } else {
            "Some apps couldn't update. Try updating them again."
        };
        let output = Command::new("flatpak")
            .args(["update", "-y", "--noninteractive"])
            .env("LC_ALL", "C").output()
            .map_err(|_| failed.to_string())?;
        if !output.status.success() {
            return Err(update_error(failed, &output));
        }
        // And what no app uses anymore (old runtimes) makes room.
        let _ = Command::new("flatpak").args(["uninstall", "--unused", "-y", "--noninteractive"]).status();
    }
    progress(match staged {
        Some(true) => "Done. Restart your PC to use the newest Monet.",
        Some(false) => "Monet and your apps are up to date.",
        None => "Updates finished. Check Settings → Updates for any pending restart.",
    });
    Ok(())
}

/// A line for whoever started the update. Settings may have closed since: the
/// update carries on instead of stopping at a closed pipe.
fn progress(line: &str) {
    let _ = writeln!(std::io::stdout(), "{line}");
}

fn helper_make_default() -> Res<()> {
    require_root()?;
    let mut efi = efi()?;
    let current = boot::boot_current(&efi).map_err(|e| e.to_string())?;
    match boot::move_to_front(&mut efi, current) {
        Ok(true) => println!("Monet now starts by default."),
        Ok(false) => println!("Monet already starts by default."),
        Err(EfiError::Invalid(_)) => return Err("Monet's boot entry isn't in the boot order.".into()),
        Err(e) => return Err(e.to_string()),
    }
    Ok(())
}

// ---------------------------------------------------------------- dialogs

fn has(cmd: &str) -> bool {
    Command::new("sh")
        .args(["-c", &format!("command -v {cmd} >/dev/null 2>&1")])
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

/// Words in the person's language, from Monet's catalog (the session's
/// `monet-quick say` looks them up), with %1, %2... filled in. English when
/// there's no translation or no helper.
fn say(text: &str, values: &[&str]) -> String {
    let said = windows_setup::libexec_dir()
        .map(|dir| dir.join("monet-quick"))
        .and_then(|helper| Command::new(helper).arg("say").arg(text).args(values).output().ok())
        .filter(|out| out.status.success() && !out.stdout.is_empty())
        .map(|out| String::from_utf8_lossy(&out.stdout).trim_end_matches('\n').to_string());
    said.unwrap_or_else(|| {
        let mut english = text.to_string();
        for (i, value) in values.iter().enumerate().rev() {
            english = english.replace(&format!("%{}", i + 1), value);
        }
        english
    })
}

/// Asks a yes/no question with a native dialog. Without a dialog tool the
/// click that started us counts as the answer.
fn ask(title: &str, text: &str, ok_label: &str) -> bool {
    let (title, text, ok_label, cancel) = (say(title, &[]), say(text, &[]), say(ok_label, &[]), say("Cancel", &[]));
    if has("kdialog") {
        // A question, not a warning: no warning sign for "Set up Windows?".
        return Command::new("kdialog")
            .args([
                "--title",
                title.as_str(),
                "--yes-label",
                ok_label.as_str(),
                "--no-label",
                cancel.as_str(),
                "--yesno",
                text.as_str(),
            ])
            .status()
            .map(|s| s.success())
            .unwrap_or(false);
    }
    if has("zenity") {
        return Command::new("zenity")
            .args([
                "--question",
                "--title",
                title.as_str(),
                "--text",
                text.as_str(),
                "--ok-label",
                ok_label.as_str(),
                "--cancel-label",
                cancel.as_str(),
            ])
            .status()
            .map(|s| s.success())
            .unwrap_or(false);
    }
    true
}

fn show_error(message: &str, gui: bool) {
    if message.is_empty() {
        return;
    }
    // A message made of one marked sentence is said in the person's language.
    let said = say(message, &[]);
    let message = said.as_str();
    eprintln!("{message}");
    if gui && !std::io::stderr().is_terminal() {
        // What went wrong, then, after a blank line, the details behind a button.
        let (text, details) = message.split_once("\n\n").unwrap_or((message, ""));
        if has("kdialog") {
            let mut cmd = Command::new("kdialog");
            cmd.args(["--title", "Monet"]);
            if details.trim().is_empty() {
                cmd.args(["--sorry", text]);
            } else {
                cmd.args(["--detailedsorry", text, details]);
            }
            let _ = cmd.status();
        } else if has("zenity") {
            let _ = Command::new("zenity").args(["--warning", "--title", "Monet", "--text", text]).status();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn restart_uses_the_desktop_identity_and_retains_inhibitor_checks() {
        let command = restart_command_for("desktop-user");
        assert_eq!(command.get_program(), "systemd-run");
        let args: Vec<_> = command.get_args().collect();
        assert_eq!(args, ["--user", "--machine=desktop-user@.host", "--wait", "--pipe", "--quiet", "--collect",
            "--setenv=SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT=1", "--setenv=SYSTEMCTL_SKIP_AUTO_KEXEC=1",
            "systemctl", "--check-inhibitors=yes", "reboot"]);
    }

    #[test]
    fn reboot_requires_the_live_desktop_workers_explicit_acceptance() {
        for answer in ["", "cancel\n", "continue", "continue later\n", "continue\r\n", "anything else\n"] {
            let mut input = std::io::Cursor::new(answer);
            let mut output = Vec::new();
            assert!(await_saved_apps(&mut input, &mut output).is_err());
            assert_eq!(output, b"MONET-SWITCH-READY\n");
        }
        assert!(await_saved_apps(&mut std::io::Cursor::new("continue\n"), &mut Vec::new()).is_ok());
    }

    #[test]
    fn a_lost_desktop_pipe_never_accepts_the_restart() {
        struct Closed;
        impl Write for Closed {
            fn write(&mut self, _: &[u8]) -> std::io::Result<usize> {
                Err(std::io::ErrorKind::BrokenPipe.into())
            }
            fn flush(&mut self) -> std::io::Result<()> { Ok(()) }
        }
        let mut input = std::io::Cursor::new("continue\n");
        assert!(await_saved_apps(&mut input, &mut Closed).is_err());
        assert_eq!(input.position(), 0);
    }

    #[test]
    fn betas_and_their_releases_are_switched_to_with_the_signature_checked() {
        let command = switch_command(true, "ghcr.io/jonathanwenell/monet:0.9.8-7-beta.1");
        assert_eq!(command.get_program(), "bootc");
        let args: Vec<_> = command.get_args().collect();
        assert_eq!(args, ["switch", "--enforce-container-sigpolicy", "ghcr.io/jonathanwenell/monet:0.9.8-7-beta.1"]);
        let command = switch_command(false, "ghcr.io/jonathanwenell/monet-amd:latest");
        assert_eq!(command.get_program(), "rpm-ostree");
        let args: Vec<_> = command.get_args().collect();
        assert_eq!(args, ["rebase", "ostree-image-signed:docker://ghcr.io/jonathanwenell/monet-amd:latest"]);
    }

    #[test]
    fn reads_bootc_update_checks() {
        let found = "Update available for: ostree-image-signed:docker://ghcr.io/jonathanwenell/monet:latest\n  Version: 0.5.2\n  Digest: sha256:abc\n";
        assert_eq!(parse_bootc_check(found), Some((true, Some("0.5.2".to_string()))));
        assert_eq!(parse_bootc_check("Update available for: docker://x\n  Digest: sha256:abc\n"), Some((true, None)));
        assert_eq!(parse_bootc_check("No changes in: ostree-image-signed:docker://x\n"), Some((false, None)));
        assert_eq!(parse_bootc_check("error: something else\n"), None);
    }

    #[test]
    fn reads_why_windows_setup_stopped() {
        let stopped = "0\tthere isn't enough free space on the disk for Windows\n";
        assert_eq!(stop_reason(stopped).as_deref(), Some("there isn't enough free space on the disk for Windows"));
        assert_eq!(stop_reason("0\tGetting Windows ready\n"), None);
        assert_eq!(stop_reason("45\tDownloading Windows\n"), None);
        assert_eq!(stop_reason(""), None);
        assert_eq!(capitalized("there isn't room"), "There isn't room");
        assert_eq!(capitalized(""), "");
    }

    #[test]
    fn counts_app_updates() {
        assert_eq!(count_app_updates(""), 0);
        assert_eq!(count_app_updates("org.mozilla.firefox\ncom.valvesoftware.Steam\n\n"), 2);
        assert_eq!(count_app_updates("Application ID\norg.mozilla.firefox\n"), 1);
    }
}
