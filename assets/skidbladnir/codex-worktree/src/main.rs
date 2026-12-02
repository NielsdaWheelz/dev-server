// The native manager owns allocation, materialization, registration and cleanup.
use anyhow::{Context, Result, ensure};
use codex_config::config_toml::{ConfigToml, ProjectConfig};
use codex_exec_server::{EnvironmentManager, LOCAL_FS};
use codex_git_utils::{get_git_repo_root, resolve_root_git_project_for_trust};
use codex_utils_absolute_path::AbsolutePathBuf;
use codex_worktree::{CreateWorktree, WorktreeManager, WorktreeSettings};
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::HashMap, fs, io, os::unix::fs::MetadataExt, path::{Path, PathBuf}, process::Command};

#[derive(Deserialize)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Call {
    codex_home: PathBuf,
    root_setting: Option<String>,
    projects: Option<HashMap<String, ProjectConfig>>,
    request: Request,
}

#[derive(Deserialize)]
#[serde(tag = "operation", rename_all = "snake_case", deny_unknown_fields)]
enum Request {
    Check { source: PathBuf },
    Create { source: PathBuf },
    ModelPrepare { source: PathBuf, revision: Option<String> },
    ModelCreate { source: PathBuf, thread: String, head: String },
    List { source: PathBuf },
    Browse { source: PathBuf, after: String },
    Bind { source: PathBuf, checkout: PathBuf, thread: String },
    Owner { checkout: PathBuf },
    Remove { source: PathBuf, checkout: PathBuf, thread: String, head: String, registration: String },
}

fn valid_thread(value: &str) -> bool {
    uuid::Uuid::parse_str(value).is_ok_and(|id| id.to_string() == value)
}

// The pinned public creation API chooses its bucket internally. Resolve and
// freeze the commit using Git's read-only ref interface before crossing that boundary.
fn prepare_base(cwd: &Path, revision: Option<String>) -> Result<Value> {
    let base = match revision {
        Some(value) if !value.trim().is_empty() && value.len() <= 128 => value,
        Some(_) => return Ok(json!({"state":"refused","reason":"invalid_ref"})),
        None => match codex_worktree::default_worktree_base(cwd) {
            Ok(base) => base,
            Err(_) => return Ok(json!({"state":"refused","reason":"default_ref_unavailable"})),
        },
    };
    let mut git = Command::new("git");
    git.env_clear();
    for key in ["PATH","HOME","XDG_CONFIG_HOME","GIT_CONFIG_GLOBAL","GIT_CONFIG_SYSTEM","GIT_CONFIG_NOSYSTEM"] {
        if let Some(value) = std::env::var_os(key) { git.env(key, value); }
    }
    let reply = git.current_dir(cwd).env("GIT_TERMINAL_PROMPT","0").args([
        "-c", codex_git_utils::SAFE_BARE_REPOSITORY_CONFIG, "-c", "core.hooksPath=/dev/null",
        "-c", "core.fsmonitor=", "rev-parse", "--verify", "--end-of-options", &format!("{base}^{{commit}}"),
    ]).output()?;
    let head = std::str::from_utf8(&reply.stdout)?.trim();
    if !reply.status.success() || !valid_head(head) {
        return Ok(json!({"state":"refused","reason":"ref_unavailable","base":base}));
    }
    Ok(json!({"state":"ready","base":base,"head":head}))
}

fn valid_head(value: &str) -> bool {
    matches!(value.len(),40|64) && value.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
}

// An allocator can reuse a four-hex bucket after a checkout was removed.
// A prior confirmation belongs to the selected Git link, even at the same HEAD.
fn registration(root: &Path) -> Result<String> {
    let link = fs::symlink_metadata(root.join(".git"))?;
    ensure!(link.is_file(), "checkout registration changed");
    Ok(format!("{:x}:{:x}:{:x}:{:x}", link.dev(), link.ino(), link.ctime(), link.ctime_nsec()))
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<()> {
    if std::env::args().skip(1).eq(["--protocol"]) {
        println!("codex-worktree/3 ccf9be8cc458bd6b8336fe84d68d8893f2691a5e");
        return Ok(());
    }
    let call: Call = serde_json::from_reader(io::stdin().lock())?;
    ensure!(call.codex_home.is_absolute(), "invalid profile home");
    let settings: Option<HashMap<String, Value>> = call.root_setting.map(|root| {
        HashMap::from([("git-worktree-root".into(), Value::String(root))])
    });
    let manager = WorktreeManager::new(WorktreeSettings::for_cli(&call.codex_home, settings.as_ref())?);
    let config = ConfigToml { projects: call.projects, ..Default::default() };
    // Match native startup policy for a local SDK writer. Preparing the
    // environment registry performs discovery without starting a remote connection.
    let source = match &call.request {
        Request::Check { source } | Request::Create { source } | Request::ModelPrepare { source, .. }
        | Request::ModelCreate { source, .. } | Request::Bind { source, .. } | Request::Remove { source, .. } => Some(source),
        _ => None,
    };
    let admissible = async {
        if source.is_some() || matches!(call.request, Request::Browse { .. }) {
            ensure!(!EnvironmentManager::prepare_from_codex_home(&call.codex_home).await?.default_environment_is_remote(), "worktree_remote");
        }
        if let Some(source) = source {
            let source = AbsolutePathBuf::from_absolute_path(source)?;
            let root = resolve_root_git_project_for_trust(LOCAL_FS.as_ref(), &source).await;
            let policy = config.get_active_project(source.as_path(), root.as_ref().map(AbsolutePathBuf::as_path));
            ensure!(!policy.is_some_and(|project| project.is_untrusted()), "worktree_untrusted");
        }
        anyhow::Ok(())
    }.await;
    if let Err(error) = admissible {
        if matches!(call.request, Request::ModelPrepare { .. } | Request::ModelCreate { .. }) {
            serde_json::to_writer(io::stdout().lock(), &json!({"state":"refused","reason":"source_unavailable"}))?;
            return Ok(());
        }
        return Err(error);
    }
    let output = match call.request {
        Request::Check { .. } => Value::Null,
        Request::Create { source } => {
            ensure!(source.is_absolute(), "invalid working directory");
            json!(manager.create(&CreateWorktree { source_cwd: source, base: None })?)
        }
        Request::ModelPrepare { source, revision } => prepare_base(&source, revision)?,
        Request::ModelCreate { source, thread, head } => {
            ensure!(valid_thread(&thread) && valid_head(&head), "invalid thread or frozen commit");
            let checkout = manager.create(&CreateWorktree { source_cwd: source, base: Some(head) })?;
            let registered = manager.bind_thread(&checkout.root, &thread).is_ok()
                && manager.owner(&checkout.root).is_ok_and(|current| current.as_deref() == Some(thread.as_str()));
            json!({"checkout": checkout, "registered": registered})
        }
        Request::List { source } => json!(manager.list(&source)?),
        Request::Browse { source, after } => {
            let repository = get_git_repo_root(&source).context("a local Git repository is required")?;
            let mut entries = Vec::new();
            let mut next = None;
            for tree in manager.list(&repository)? {
                let root = tree.root.to_str().context("checkout path is not valid UTF-8")?;
                if root <= after.as_str() {
                    continue;
                }
                if entries.len() == 24 {
                    next = entries.last().and_then(|entry: &Value| entry.get("root")).cloned();
                    break;
                }
                let mut entry = json!({"root":root,"head":tree.head_sha});
                if let Ok(stamp) = registration(&tree.root) {
                    entry["registration"] = json!(stamp);
                }
                match manager.owner(&tree.root) {
                    Ok(Some(owner)) => entry["ownerThread"] = json!(owner),
                    Ok(None) => entry["state"] = json!("unowned"),
                    Err(_) => entry["state"] = json!("unavailable"),
                }
                entries.push(entry);
            }
            json!({"worktrees":entries,"next":next})
        }
        Request::Bind { checkout, thread, .. } => {
            ensure!(valid_thread(&thread), "invalid thread");
            manager.bind_thread(&checkout, &thread)?;
            json!(manager.owner(&checkout)?)
        }
        Request::Owner { checkout } => json!(manager.owner(&checkout)?),
        Request::Remove { source, checkout, thread, head, registration: stamp } => {
            ensure!(thread.is_empty() || valid_thread(&thread), "invalid thread");
            let repository = get_git_repo_root(&source).context("a local Git repository is required")?;
            let expected_owner = (!thread.is_empty()).then_some(thread.as_str());
            let selected = manager.list(&repository)?.into_iter().any(|tree| tree.root == checkout && tree.head_sha == head)
                && registration(&checkout)? == stamp
                && manager.owner(&checkout)?.as_deref() == expected_owner;
            let state = if !selected {
                "refused"
            } else if manager.remove(&source, &checkout).is_ok() {
                "applied"
            } else if registration(&checkout).is_ok_and(|current| current == stamp) {
                "retained"
            } else {
                "unknown"
            };
            json!({"state": state})
        }
    };
    serde_json::to_writer(io::stdout().lock(), &output)?;
    Ok(())
}
