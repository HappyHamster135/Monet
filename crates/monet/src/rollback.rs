//! Queue and verify a saved deployment without toggling an already queued rollback.
use serde::Deserialize;
use serde_json::Value;
use std::process::Output;

use crate::{update_error, Res};

#[derive(Deserialize)]
struct Status {
    deployments: Vec<Deployment>,
}

#[derive(Deserialize)]
struct Deployment {
    id: String,
    #[serde(default)]
    booted: bool,
    #[serde(default)]
    staged: bool,
    #[serde(flatten)]
    details: serde_json::Map<String, Value>,
}

impl Deployment {
    fn needs_rpm_ostree(&self) -> bool {
        // bootc cannot mutate rpm-ostree package layering. Use rpm-ostree's
        // deployment handling for local OCI imports too, without image lookup.
        self.details.get("container-image-reference").and_then(Value::as_str)
            .is_some_and(|s| s.starts_with("ostree-unverified-image:oci:")
                || s.starts_with("ostree-image-signed:oci:")
                || s.starts_with("ostree-unverified-image:oci-archive:")
                || s.starts_with("ostree-image-signed:oci-archive:"))
            || self.details.get("regenerate-initramfs") == Some(&Value::Bool(true))
            || ["requested-packages", "requested-local-packages", "requested-base-removals",
                "requested-base-local-replacements", "requested-base-remote-replacements",
                "requested-local-fileoverride-packages", "packages", "base-removals",
                "base-local-replacements", "base-remote-replacements"].iter().any(|key| {
                self.details.get(*key).is_some_and(|v| match v {
                    Value::Array(items) => !items.is_empty(),
                    Value::Object(items) => !items.is_empty(),
                    _ => false,
                })
            })
    }
}

impl Status {
    fn parse(data: &[u8]) -> Res<Self> {
        let invalid = "The saved system list couldn't be read. Try again.";
        let status: Self = serde_json::from_slice(data).map_err(|_| invalid.to_string())?;
        let mut ids = std::collections::HashSet::new();
        if status.deployments.iter().filter(|d| d.booted).count() != 1
            || status.deployments.iter().skip(1).any(|d| d.staged)
            || status.deployments.iter().any(|d| d.id.is_empty() || !ids.insert(&d.id)
                || (d.booted && d.staged)) {
            return Err(invalid.into());
        }
        Ok(status)
    }

    fn target(&self) -> Res<&Deployment> {
        self.deployments.iter().find(|d| !d.booted && !d.staged)
            .ok_or_else(|| "There's no earlier Monet on this PC to go back to.".into())
    }
}

pub fn queue(has_bootc: bool, mut run: impl FnMut(&str, &[&str]) -> Res<Output>) -> Res<()> {
    let before = run("rpm-ostree", &["status", "--json"])?;
    if !before.status.success() {
        return Err(update_error("Couldn't read the saved systems.", &before));
    }
    let before = Status::parse(&before.stdout)?;
    let target = before.target()?;
    if before.deployments[0].id == target.id {
        return Ok(());
    }
    let backend = if has_bootc && !before.deployments.iter().any(Deployment::needs_rpm_ostree) {
        "bootc"
    } else {
        "rpm-ostree"
    };
    if backend == "rpm-ostree" && before.deployments.iter().any(|d| d.staged) {
        // bootc rollback discards a pending upgrade itself. rpm-ostree requires
        // that step explicitly; never remove a retained rollback deployment.
        let cleanup = run("rpm-ostree", &["cleanup", "-p"])?;
        if !cleanup.status.success() {
            return Err(update_error("Couldn't cancel the pending update before going back.", &cleanup));
        }
        let refreshed = run("rpm-ostree", &["status", "--json"])?;
        if !refreshed.status.success() {
            return Err(update_error("Couldn't recheck the saved systems.", &refreshed));
        }
        let refreshed = Status::parse(&refreshed.stdout)?;
        if refreshed.deployments.iter().any(|d| d.staged)
            || !refreshed.deployments[0].booted || refreshed.target()?.id != target.id
            || refreshed.deployments[0].id != before.deployments.iter().find(|d| d.booted).unwrap().id {
            return Err("The saved systems changed. Refresh Updates before going back.".into());
        }
    }
    let output = run(backend, &["rollback"])?;
    if !output.status.success() {
        return Err(update_error("Couldn't choose the previous Monet.", &output));
    }
    let after = run("rpm-ostree", &["status", "--json"])?;
    if !after.status.success() {
        return Err(update_error("Couldn't verify which Monet starts next. Check Updates before restarting.", &after));
    }
    let after = Status::parse(&after.stdout)?;
    let next = &after.deployments[0];
    if next.id != target.id || next.booted || next.staged {
        return Err("The previous Monet wasn't selected for the next restart. Check Updates and try again.".into());
    }
    Ok(())
}

/// Called under the same lock as rollback. An automatic update that passed its
/// earlier service conditions must not replace a recovery selection made since.
pub fn require_running_default(mut run: impl FnMut(&str, &[&str]) -> Res<Output>) -> Res<()> {
    let output = run("rpm-ostree", &["status", "--json"])?;
    if !output.status.success() {
        return Err(update_error("Couldn't verify which Monet starts next. Refresh Updates before installing.", &output));
    }
    let status = Status::parse(&output.stdout)?;
    let next = &status.deployments[0];
    if !next.booted && !next.staged {
        return Err("The selected system is waiting for a restart. Restart before installing another update.".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::process::ExitStatusExt;
    use serde_json::json;

    fn output(code: i32, stdout: &str, stderr: &str) -> Output {
        Output { status: std::process::ExitStatus::from_raw(code << 8),
            stdout: stdout.as_bytes().into(), stderr: stderr.as_bytes().into() }
    }

    fn status(queued: bool, local: bool) -> String {
        let current = json!({"id":"current.0", "booted":true});
        let mut previous = json!({"id":"previous.0", "booted":false, "pinned":true});
        if local {
            previous["requested-local-packages"] = json!(["vpn-1.0"]);
            previous["container-image-reference"] = json!("ostree-unverified-image:oci:/var/lib/test");
        }
        json!({"deployments": if queued { vec![previous, current] } else { vec![current, previous] }}).to_string()
    }

    #[test]
    fn pending_recovery_cannot_be_replaced_by_an_update() {
        let error = require_running_default(|program, args| {
            assert_eq!(program, "rpm-ostree");
            assert_eq!(args, ["status", "--json"]);
            Ok(output(0, &status(true, false), ""))
        }).unwrap_err();
        assert!(error.contains("Restart before installing"));
        require_running_default(|_, _| Ok(output(0, &status(false, true), ""))).unwrap();
        let staged = json!({"deployments":[{"id":"new.0","staged":true},
            {"id":"current.0","booted":true},{"id":"old.0"}]}).to_string();
        require_running_default(|_, _| Ok(output(0, &staged, ""))).unwrap();
        for invalid in ["{}", "{\"deployments\":[]}", "{\"deployments\":[{\"id\":\"a\",\"booted\":true},{\"id\":\"b\",\"staged\":true}]}"] {
            assert!(require_running_default(|_, _| Ok(output(0, invalid, ""))).is_err());
        }
        assert!(require_running_default(|_, _| Ok(output(1, "", "Permission denied"))).unwrap_err().contains("Permission denied"));
    }

    #[test]
    fn queues_signed_and_layered_local_systems_and_checks_the_exact_deployment() {
        for (bootc, local, backend) in [(true, false, "bootc"), (true, true, "rpm-ostree"), (false, false, "rpm-ostree")] {
            let mut calls = Vec::new();
            queue(bootc, |program, args| {
                calls.push((program.to_string(), args.join(" ")));
                Ok(output(0, &status(calls.len() == 3, local), ""))
            }).unwrap();
            assert_eq!(calls, [("rpm-ostree".into(), "status --json".into()),
                (backend.into(), "rollback".into()), ("rpm-ostree".into(), "status --json".into())]);
        }
    }

    #[test]
    fn a_repeated_request_never_reverses_the_pending_rollback() {
        let mut calls = 0;
        queue(true, |_, args| {
            calls += 1;
            assert_eq!(args, ["status", "--json"]);
            Ok(output(0, &status(true, false), ""))
        }).unwrap();
        assert_eq!(calls, 1);
    }

    #[test]
    fn failures_keep_the_real_reason_and_never_retry_another_backend() {
        let mut calls = 0;
        let error = queue(true, |_, _| {
            calls += 1;
            Ok(if calls == 1 { output(0, &status(false, false), "") }
                else { output(1, "", "error: Read-only file system") })
        }).unwrap_err();
        assert_eq!(calls, 2);
        assert!(error.contains("Read-only file system"));
        assert!(!error.contains("no earlier"));
    }

    #[test]
    fn success_exit_without_the_expected_boot_selection_is_not_success() {
        for after in [status(false, false), status(true, false).replace("previous.0", "another.0"), "{}".into()] {
            let mut calls = 0;
            let before = status(false, false);
            assert!(queue(true, |_, _| {
                calls += 1;
                Ok(output(0, if calls == 3 { &after } else { &before }, ""))
            }).is_err());
        }
    }

    #[test]
    fn malformed_or_missing_saved_systems_never_run_a_rollback() {
        for data in ["{}", "{\"deployments\":[]}", "{\"deployments\":[null]}",
            "{\"deployments\":[{\"id\":\"only\",\"booted\":true}]}",
            "{\"deployments\":[{\"id\":\"a\",\"booted\":true},{\"id\":\"b\",\"booted\":true}]}"] {
            assert!(queue(true, |_, args| {
                assert_eq!(args, ["status", "--json"]);
                Ok(output(0, data, ""))
            }).is_err());
        }
    }

    #[test]
    fn a_staged_update_is_never_the_saved_rollback_target() {
        let mut before: Value = serde_json::from_str(&status(false, false)).unwrap();
        before["deployments"].as_array_mut().unwrap().insert(0,
            json!({"id":"downloaded.0", "staged":true}));
        let mut calls = 0;
        queue(true, |program, args| {
            calls += 1;
            if calls == 2 { assert_eq!((program, args), ("bootc", ["rollback"].as_slice())); }
            Ok(output(0, &if calls == 3 { status(true, false) } else { before.to_string() }, ""))
        }).unwrap();
        assert_eq!(calls, 3);
    }

    #[test]
    fn failed_status_reads_do_not_claim_success() {
        for fail_at in [1, 3] {
            let mut calls = 0;
            let error = queue(true, |_, _| {
                calls += 1;
                Ok(if calls == fail_at { output(1, "", "System service unavailable") }
                    else { output(0, &status(false, false), "") })
            }).unwrap_err();
            assert_eq!(calls, fail_at);
            assert!(error.contains("System service unavailable"));
        }
    }

    #[test]
    fn layered_rollback_cancels_only_the_staged_update_and_rechecks_the_target() {
        for changed in [false, true] {
            let mut before: Value = serde_json::from_str(&status(false, true)).unwrap();
            before["deployments"].as_array_mut().unwrap().insert(0,
                json!({"id":"downloaded.0", "staged":true}));
            let mut calls = Vec::new();
            let result = queue(true, |program, args| {
                assert_eq!(program, "rpm-ostree");
                calls.push(args.join(" "));
                let data = match calls.len() {
                    1 => before.to_string(),
                    3 if changed => status(false, true).replace("previous.0", "changed.0"),
                    3 => status(false, true),
                    _ => status(true, true),
                };
                Ok(output(0, &data, ""))
            });
            if changed {
                assert!(result.unwrap_err().contains("changed"));
                assert_eq!(calls, ["status --json", "cleanup -p", "status --json"]);
            } else {
                result.unwrap();
                assert_eq!(calls, ["status --json", "cleanup -p", "status --json", "rollback", "status --json"]);
            }
        }
    }
}
