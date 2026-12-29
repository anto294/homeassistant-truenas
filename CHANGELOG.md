# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.3.0] - 2026-12-29

The first stable release since 2.2.2, and one about reliability: the whole integration was
reviewed several times, and tried on real TrueNAS systems. It collects the betas from
2.3.0b1 to 2.3.0b5, and their sections below have every detail.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.
- **Check your templates** for the attributes under **Removed**. Where they are gone, they
  always said the same.
- **Check your automations for these changes:**
  - Entities are unavailable more often, as they no longer keep an old state. An
    automation that waits for a change from `on` to `off` misses one that happens
    meanwhile. One that only says `to`, as the examples in the README do, does not.
  - The scrub actions now fail if TrueNAS cannot do it, so the automation stops at that
    step. With `continue_on_error: true` on the step it goes on, as it did before.
  - An automation that runs when a replication becomes `FAILED` or `SUCCESS` can now also
    run after a restart of TrueNAS, as it already could when only the connection was lost.
    With `not_from: unavailable` in its trigger it does not.
- **This version has been tried with TrueNAS 25.10.10 and 27.0.1.** Every action that
  exists there has run on both, in a virtual machine, and so have an app update and the
  update from one to the other. 25.04 stays supported through the automated tests, but has
  not been tried on a real system.

### Added

- A TrueNAS release that is newer than this integration is now used through the newest API
  version that both know, so an upgrade should not break the integration. TrueNAS keeps
  serving older versions next to its own.
- The actions have their names and descriptions in Italian, Portuguese (Brazil), Russian,
  Slovak and Spanish too, and each says which entity to use it on.

### Changed

- The integration gives Home Assistant less than half as much to store: on a NAS with 29
  datasets it was about 22 entities per poll instead of 46. The Available attribute of
  datasets, and Available and Total of pools, are now rounded to four digits. Every write
  to a pool changed them on all its datasets.
- On TrueNAS 25.10 and later, the service actions use `service.control`. TrueNAS 27.0
  removed the methods that they used before.
- The host can be the address of the web interface as copied from the browser, such as
  `https://truenas.lan/ui/`. An error about the API key now shows under the API key.
- Home Assistant no longer asks TrueNAS for fields of VMs, containers and apps that it
  does not use, as some hold secrets.

### Removed

- Attributes that always said the same: Is decrypted on pools, Hddstandby force and
  Acousticlevel on disks, and Image on the VMs of TrueNAS 25.10 and later. Togglesmart now
  only shows on TrueNAS 25.04, as later releases do not have that setting.

### Fixed

**Values that were old or wrong**

- If TrueNAS went on refusing one query, its entities showed the last values for ever, so
  a degraded pool could look healthy. They now become unavailable after about five
  minutes.
- What TrueNAS does not list is unavailable at once. While Docker is not running it lists
  no apps, and they were shown as still running.
- The memory usage showed up to 100% for a minute after every start of TrueNAS.
- The CPU, memory and network sensors could stop at their last values for weeks.
- A replication was unknown after a restart of TrueNAS until its next run, even if the
  last one had failed.
- The free space and the errors of an offline pool showed 0, and the entities of its
  datasets were removed after an hour. The first two are now unknown, and the datasets
  stay, as unavailable.
- The Checksum attribute of a dataset showed `1`, and a date that TrueNAS does not have
  showed `0`.

**Actions and updates**

- The scrub actions reported success even if TrueNAS could not do it, and went by a state
  that was up to a minute old. They now look at the pool first, wait until TrueNAS has done
  it, and fail with its reason.
- An action failed if the connection had been closed since the last poll. It now goes out
  over a new one, which matters most for a shutdown on low battery. An action that was
  already sent is never repeated.
- After an update from Home Assistant, an app could not be updated again until a restart,
  and TrueNAS not for up to 12 hours. Both now follow the job on TrueNAS, and the log says
  why one failed. An app no longer looks up to date in the middle of its update.
- An update of TrueNAS that was already known is no longer hidden for 12 hours when
  TrueNAS cannot reach its update server.

**Connection and setup**

- When the web interface of TrueNAS started again, such as for a new certificate, all
  entities were unavailable for a minute.
- TrueNAS 27.0 can refuse a good API key once, and Home Assistant then asked for a new one.
- The setup form accepted an API key that may not read the system, and the entry then
  failed without a clear reason. The form now names the role that the user of the key
  needs.
- If TrueNAS sent something unexpected for one kind of item, such as the VMs, every entity
  became unavailable. Now only those items keep their last values, and the log says so.
- With hundreds of datasets, Home Assistant stopped for a moment at every poll.
- After an upgrade of TrueNAS, the version on the **System** device stayed as it was until
  Home Assistant was restarted, and after one from 25.04 the VMs could too.
- On TrueNAS 25.04, one container or VM without a memory limit kept the integration from
  loading, and reading the disk temperatures could wake up sleeping disks.
- The Portuguese (Brazil) translation was never shown.

**Privacy**

- Diagnostics and the debug log held the serial number of each disk, in the identifier
  that repeats it. The diagnostics also held the address of TrueNAS, in the web page of
  each app. If you attached either to a public issue, you may want to remove it.

## [2.3.0b5] - 2026-12-29

This beta also contains everything in the four before it, and replaces them. After TrueNAS
27.0.1, a TrueNAS 25.10.10 has now been tried in the same way, in a virtual machine: every
action that exists there, the cron job switch, an app update, and a system update to
27.0.1, which kept every entity. What is fixed here was found that way. TrueNAS 25.04 has
not been tried on a real system.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.
- An automation that runs when a replication becomes `FAILED` or `SUCCESS` can now also run
  after a restart of TrueNAS, as it already could when only the connection was lost. With
  `not_from: unavailable` in its trigger it does not.
- Since 2.3.0b4, an automation that runs one of the scrub actions stops at that step when
  TrueNAS cannot do it. With `continue_on_error: true` on the step it goes on, as it did
  before.
- If a template or an automation reads one of the attributes under **Removed** in 2.3.0b1
  or 2.3.0b2, change it first. Where they are gone, they always said the same.
- Since 2.3.0b3 entities are unavailable more often than in 2.2, as they no longer keep an
  old state. An automation that waits for a change from `on` to `off` misses one that
  happens meanwhile. One that only says `to`, as the examples in the README do, does not.

### Fixed

- After TrueNAS restarted, a replication was unknown until its next run, even if the last
  one had failed. TrueNAS forgets the job then, but not how it ended, so the sensor now
  keeps saying `SUCCESS` or `FAILED`, with the time. It also says `FAILED` if TrueNAS
  refuses the settings of the task, so that it never gets a job.

## [2.3.0b4] - 2026-12-29

This beta also contains everything in the three before it, and replaces them. Every action
has now run on a real TrueNAS 27.0.1, in a virtual machine, and so have an app update and a
system update. What is fixed here was found that way. TrueNAS 25.04 and 25.10 have not been
tried on a real system.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.
- If an automation runs one of the scrub actions, it now stops at that step when TrueNAS
  cannot do it. With `continue_on_error: true` on the step it goes on, as it did before.
- If a template or an automation reads one of the attributes under **Removed** in 2.3.0b1
  or 2.3.0b2, change it first. Where they are gone, they always said the same.
- Since 2.3.0b3 entities are unavailable more often than in 2.2, as they no longer keep an
  old state. An automation that waits for a change from `on` to `off` misses one that
  happens meanwhile. One that only says `to`, as the examples in the README do, does not.

### Fixed

- The scrub actions reported success even if TrueNAS could not do it, for example because
  the scrub had been paused on TrueNAS itself. They now wait until TrueNAS has done it, and
  fail with its reason. The pool scan sensor also showed the old state for up to a minute
  after a pause or a stop, so that resuming the scrub right away was refused.
- The scrub actions check what the pool is doing now, as the other actions do. They went by
  the last poll, so a scrub that had started on TrueNAS itself less than a minute before
  could not be paused.
- After every start of TrueNAS, the memory usage showed up to 100% for a minute, which can
  set off an automation for a system that runs out of memory. For the seconds while it was
  off, TrueNAS reports 0 as the available memory. These no longer count, nor do they for
  the ARC size.
- The diagnostics no longer contain the address of TrueNAS, which was left in the web page
  of each app.
- When TrueNAS closed the connection between two polls, all entities were unavailable for a
  minute, although it was there. It does so when its web interface starts again, to apply a
  setting or a new certificate. The next poll now connects again.
- While TrueNAS updated an app, its update entity could say that the app was up to date.
  TrueNAS stops the app before it downloads the new image, and a stopped app has no update.
  It now stays on until the update is over.

## [2.3.0b3] - 2026-12-29

This beta also contains everything in 2.3.0b1 and 2.3.0b2, and replaces them. None of its
actions has run on a real system yet either, so restarting a service and updating an app
are still the most useful things to check.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.
- If a template or an automation reads one of the attributes under **Removed** in 2.3.0b1
  or 2.3.0b2, change it first. Where they are gone, they always said the same.
- Entities are unavailable more often than before, as they no longer keep an old state. An
  automation that waits for a change from `on` to `off` misses one that happens
  meanwhile. One that only says `to`, as the examples in the README do, does not.

### Changed

- When you add or reconfigure a system, an error about the API key shows under the API key,
  no longer under the host.
- The host can be the address of the web interface as copied from the browser, such as
  `https://truenas.lan/ui/`. It gave "Unknown hostname". Spaces around the host or the API
  key are ignored too.

### Fixed

- **Old values no longer pass for current ones.** If TrueNAS went on refusing one query, its
  entities showed the last values for ever: a pool could stay healthy on a dashboard while
  it was degraded. They now become unavailable after about five minutes, and are back as
  soon as the query works. The log says which one fails, as before.
- For the same reason, everything that TrueNAS does not list is unavailable at once, also
  if it lists nothing at all. While Docker is not running, which can be the case for a while
  after TrueNAS starts, it lists no apps, and they were shown as still running. So was a
  pool as healthy after the only data pool had been exported. Their entities are still not
  removed for that.
- After an upgrade of TrueNAS from 25.04, the VMs stayed as they were until Home Assistant
  was restarted, and new ones did not appear, if 25.04 had an instance that the new
  release does not list as a VM, such as a container.
- On a system with hundreds of datasets, Home Assistant stopped for a moment at every
  poll, because the work to find removed items grew with the square of their number. With
  600 datasets it was two seconds a minute on a fast computer, and is now a few
  milliseconds.
- TrueNAS 27.0 can refuse a good API key once, while it restores its own copy of the keys.
  Home Assistant then asked for a new key and stopped updating until it got one. The key
  now counts as wrong only if TrueNAS refuses it twice in a row.
- An API key whose user may log in but not read the system, as with the `REPLICATION_ADMIN`
  role alone, was accepted by the setup form. The entry then failed with
  `'update_available'` as the reason. The form now says that the user needs at least the
  `READONLY_ADMIN` role, and so does an entry whose user lost it.
- The log no longer says that the connection failed when the integration is reloaded in the
  middle of a poll, which it also does by itself when TrueNAS gives a disk another
  identifier.
- The CPU, memory and network sensors could stop at their last values for weeks, and look
  fine. If TrueNAS refused all of them once, it was only asked again after the connection
  had been lost. It is now asked again at the next poll. While its reporting service is not
  running, TrueNAS leaves them out of its answer, and they are now unknown.
- An update of TrueNAS that was already known is no longer hidden for twelve hours when
  TrueNAS cannot reach its update server at the next check.
- On TrueNAS 25.04, reading the disk temperatures could wake up sleeping disks every few
  minutes. They are now left alone, and the temperature of such a disk is unknown until it
  wakes up. Later releases read the temperatures by themselves anyway.
- An action failed if TrueNAS or the network had closed the connection since the last poll. It
  now goes out over a new one, which matters most for a shutdown on low battery. An action
  that was already sent is never repeated.
- The **System** device shows the new version of TrueNAS after an upgrade, without a restart
  of Home Assistant.
- On hardware that tells no product or manufacturer, the devices no longer say `None by
  None`.

## [2.3.0b2] - 2026-12-29

This beta also contains everything in 2.3.0b1, and replaces that pre-release. None of its
actions has run on a real system yet either, so restarting a service and updating an app
are still the most useful things to check.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.
- If a template or an automation reads one of the attributes under **Removed**, here or in
  2.3.0b1, change it first. Where they are gone, they always said the same.

### Added

- A TrueNAS release that is newer than this integration is now used through the newest
  API version that both know. TrueNAS keeps serving older versions next to its own, so
  an upgrade should not break the integration, not even TrueNAS 28, which is to remove
  the way it logs in. Nothing changes on 25.04, 25.10 and 27.0.
- The actions have their names and descriptions in Italian, Portuguese (Brazil), Russian,
  Slovak and Spanish too, and each says which entity to use it on.

### Changed

- The Available attribute of datasets, and Available and Total of pools, are rounded to
  four digits. Every write to a pool changed them on all its datasets, so Home Assistant
  stored each of them again every minute: on a system with 29 datasets that was 24 of 47
  entities per poll, for a number that the free space sensor of the pool has already.
- Datasets are asked for without what is not used, above all without the datasets below
  each one, which TrueNAS lists again inside it. With many hundreds of datasets the
  answer could come close to the 16 MB that the integration accepts.

### Removed

- The Image attribute of VMs on TrueNAS 25.10 and later, where it always said `unknown`.

### Fixed

- The Portuguese (Brazil) translation was never shown, because its file had a name that
  Home Assistant does not look for. Everything was in English instead.
- If TrueNAS sends something unexpected for one kind of item, such as the VMs, only that
  keeps its last values, and the log says so. Before, every entity became unavailable, or
  the integration did not load at all, as with some containers of 25.04 until 2.3.0b1.
- Dates in attributes that TrueNAS does not have, such as when a pool was last scrubbed or
  a task last ran, are empty instead of `0`.

## [2.3.0b1] - 2026-12-29

A pre-release with what several reviews of the whole integration found. It was tested
with simulated answers of TrueNAS 25.04, 25.10 and 27.0, but none of its actions has run
on a real system yet. If you try it, restarting a service and updating an app are the
most useful things to check.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.
- If a template or an automation reads one of the attributes under **Removed**, change it
  first. Where they are gone, they had the same value on every system.

### Changed

- On TrueNAS 25.10 and later, the service actions use `service.control`. TrueNAS 27.0
  removed `service.start`, `service.stop`, `service.restart` and `service.reload` from
  its API and only still answers them for now, which the notes of 2.2.1 missed. The
  actions work as before, and polls no longer wait for them.
- Home Assistant no longer asks TrueNAS for fields of VMs, containers and apps that it
  does not use. Some hold secrets, such as the password of a VM's display, which were
  kept out of the logs but did not need to be sent at all.

### Removed

- Attributes for which TrueNAS has no value, so they always showed the same thing: Is
  decrypted on pools, and Hddstandby force and Acousticlevel on disks. Togglesmart now
  only shows on TrueNAS 25.04, as later releases do not have that setting.

### Fixed

- On TrueNAS 25.04, one container or VM without a memory limit made the whole
  integration fail to load. New instances have no limit, so this was common. Its
  memory is now unknown, and everything else works.
- With two or more pools, the dataset entities of a pool that was offline for more
  than an hour were removed until it came back. They now stay, as unavailable.
- The free space of an offline pool showed 0, or the last value from before, and its
  errors showed 0. They are now unknown.
- After a TrueNAS update installed from Home Assistant, the update entity could stay in
  progress for up to 12 hours, and refuse to install again. It now follows the job on
  TrueNAS, also while the job waits for another one, and the log says why one failed.
- An app updated once from Home Assistant could not be updated again until a restart
  ("Update installation already in progress"). App updates now also show their progress.
- System statistics that TrueNAS refused once, such as right after it started, stayed at
  their last value until a restart. They are asked for again when TrueNAS comes back.
- Reloading or removing an entry while one of its actions was running could leave a
  connection to TrueNAS open until Home Assistant stopped.
- Typing errors in the descriptions of the cloud sync, app and shutdown actions.
- The Checksum attribute of a dataset showed `1`. It now shows what ZFS says, such as
  `on` or `sha256`.
- Diagnostics and the debug log hid the serial number of a disk, but not the identifier
  that repeats it. If you attached either to a public issue, you may want to remove it.

## [2.2.2] - 2026-12-18

A maintenance release. Nothing changes in how the integration works.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.

### Changed

- The README now calls TrueNAS by its current name, TrueNAS Community Edition,
  which replaced SCALE with 25.04.
- The README's entities table now shows the pool entities on the **System** device,
  where they have always been, and names the **Cloudsync** device as Home Assistant
  shows it.
- The README links the project page and the documentation on drsprojects.app.
- The answer to the login is now stored as true or false, so the strict type check
  passes again with the latest mypy. Logging in works as before.
- A new `CONTRIBUTING.md` explains how changes are proposed and reviewed.

## [2.2.1] - 2026-12-11

A maintenance release for the final TrueNAS 27.0.0.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.

### Changed

- **Tried on the final TrueNAS 27.0.0 release** on a real system, after the
  27.0.0-RC.1 of 2.2.0. Every API method the integration uses was checked against
  the 27.0 API reference, and nothing needs to change.
- The comments of datasets are no longer read from TrueNAS. No entity or attribute
  showed them, and TrueNAS 27.0 moved them elsewhere in its answer.

## [2.2.0] - 2026-11-06

The first stable release since 2.1.0. It collects 2.1.1b1, 2.2.0b1, 2.2.0b2 and 2.2.0b3,
and their sections below have every detail.

### Before you upgrade

- **There is nothing to set up again.** Entries keep their name, access level and
  entity IDs.
- **This version has been tried on a real system only with TrueNAS 27.0,** currently
  27.0.0-RC.1. 25.04 and 25.10 stay supported through the automated tests, but the
  current connection client has not been tried on real systems with those versions.

### Added

- TrueNAS systems with a name starting with `truenas` are now discovered on the local
  network. Home Assistant offers them with the address filled in, and you still enter
  an API key and confirm. An announcement never changes the address of an entry.

### Changed

- The connection to TrueNAS now goes through the web session of Home Assistant, so the
  integration no longer installs a Python package of its own.
- Two entries on the same TrueNAS system now raise a repair issue in **Settings →
  System → Repairs**, instead of a warning in the log.
- VMs, containers, services and apps now show **Running** or **Not running**, and Reboot
  required shows **Problem** or **OK**. Their on and off states are the same, so
  automations keep working.
- Reboot required, pool scan, last scrub and errors, and network RX and TX are now
  diagnostic entities, so new dashboards made by Home Assistant leave them out.
- On new installations, load (5 and 15 min) and ARC size start disabled. Existing
  entities stay as they are.
- The access level options are now just **Administrator** and **Read-only**, with a
  shorter description below them. What each level does is unchanged.

### Fixed

- A revoked API key is now noticed within about 15 minutes. It used to go unnoticed for
  as long as the connection stayed open.
- The reauthentication dialog now names the entry in its title.
- A disk without a serial, such as a virtual one, no longer gets a second entity when
  TrueNAS partitions it. The entity follows the disk and keeps its ID, name and history.
- **Uptime** no longer moves by an hour when clocks change, if TrueNAS booted before the
  change.

### Documentation

- The README now covers what you can do with the integration, how data is updated,
  automation examples, known limitations, troubleshooting, and where it stands on the
  Integration Quality Scale.

## [2.2.0b3] - 2026-11-06

### Fixed

- The reauthentication dialog now names the entry in its title, so with several TrueNAS
  systems you can see which one needs a new key.

## [2.2.0b2] - 2026-11-06

### Documentation

- The README now says that this version has been tried on a real system only with
  TrueNAS 27.0. 25.04 and 25.10 stay supported through the automated tests.

### Fixed

- A revoked API key is now noticed within about 15 minutes, as the README says. Waiting
  for the next poll could make it 16.

## [2.2.0b1] - 2026-11-06

This beta also contains everything in 2.1.1b1, and replaces that pre-release.

### Documentation

- The README now shows where the integration stands on the Integration Quality Scale,
  and why discovery never changes the address of an entry.

### Changed

- The connection to TrueNAS now goes through the web session of Home Assistant, so the
  integration no longer installs a Python package of its own.
- The access level options are now just **Administrator** and **Read-only**, with a
  shorter description below them. What each level does is unchanged.

### Fixed

- The title of the reauthentication flow no longer shows a translation error, and no
  longer writes an error to the Home Assistant log.
- An entry added from a discovered system while TrueNAS did not give its id no longer
  fails **Reconfigure** and reauthentication with "unique ID mismatch". Such an entry
  made with 2.1.1b1 is repaired when it next loads.
- **Uptime** no longer moves by an hour when clocks change, if TrueNAS booted before the
  change.
- A discovered system no longer stays on offer after you add its address by hand. If you
  add it under a name, choose **Ignore**: a name cannot be matched with an address.
- Removing one of several duplicate entries of a TrueNAS system no longer clears the
  repair issue of another duplicate. It goes away when the entry holding the id does.

## [2.1.1b1] - 2026-11-06

### Documentation

- The README now covers what you can do with the integration, how data is updated,
  automation examples, known limitations and more troubleshooting.

### Added

- TrueNAS systems with a name starting with `truenas` are now discovered on the local
  network. Home Assistant offers them with the address filled in, and you still enter
  an API key and confirm.

### Changed

- Two entries on the same TrueNAS system now raise a repair issue in **Settings →
  System → Repairs**, instead of a warning in the log. It goes away when you remove one.
- VMs, containers, services and apps now show **Running** or **Not running**, and Reboot
  required shows **Problem** or **OK**. Their on and off states are the same, so
  automations keep working.
- Reboot required, pool scan, last scrub and errors, and network RX and TX are now
  diagnostic entities, so new dashboards made by Home Assistant leave them out.
- On new installations, load (5 and 15 min) and ARC size start disabled, because they
  change often and few people use them. Existing entities stay as they are.

### Fixed

- A disk without a serial, such as a virtual one, got a second entity
  (`sensor.truenas_disks_vdb_2`) when TrueNAS partitioned it and changed its
  identifier, and its first entity stayed unavailable. The entity now follows the
  disk and keeps its ID, name and history. A disk with another serial or size is
  still a new disk.
- Revoking an API key went unnoticed for as long as the connection stayed open, because
  TrueNAS keeps it going. The integration now logs in again every 15 minutes, so the
  revoked key is noticed by then and Home Assistant asks for a new one.

## [2.1.0] - 2026-11-05

The first stable release since 2.0.1. It collects 2.1.0b1, 2.1.0b2 and 2.1.0b3, and
their sections below have every detail.

### Before you upgrade

- **TrueNAS Link now requires Home Assistant 2026.11 or later.** On an older version,
  stay on 2.0.1 until you can update Home Assistant. 2.0.1's Reconfigure stops working
  on Home Assistant 2026.12, so update to this release before or together with that.
- **There is nothing to set up again.** Existing entries are migrated at startup, and
  keep their name, access level and entity IDs. **Back up Home Assistant first:** after
  the migration, an older version refuses to load the entry, so going back needs that
  backup or adding the entry again.
- **Check your automations for these changes:**
  - A failed action is now an error, so an automation can stop where it used to carry
    on. Add `continue_on_error: true` to a step that may fail.
  - An action now runs only on entities it is meant for, and gives an error on others.
  - Sensors without a value are now unknown instead of 0, and automations that compare
    them with a number do not trigger on unknown.
  - The entities of items deleted from TrueNAS are removed after about an hour, which
    loses their customizations.
  - The `icon` attribute is gone from these entities' state.

### Added

- An access level for each entry, Administrator or Read-only, in the **Configure**
  menu. New entries start as Read-only, and existing ones stay on Administrator.
- Reauthentication when TrueNAS rejects the API key.
- Alerts, reboot required, and pool scan, last scrub and errors sensors.
- `pool_scrub_start`, `pool_scrub_pause`, `pool_scrub_stop` and `replication_run`
  actions, and a switch per cron job, disabled by default.
- New items on TrueNAS get their entities without a reload.
- Translated entity names in five languages, plus complete forms and errors. Entity IDs
  do not change.

### Changed

- The setup form no longer asks for a name, and the same TrueNAS system can no longer
  be added twice.
- Verify SSL is on by default for new entries. Existing entries keep their setting.
- A lost connection now logs one message, and one when it is back.
- The connection to TrueNAS is now asynchronous, and `websockets` is pinned to 17.4.
- The README now covers installing, updating, testing pre-releases and removing through
  the Marketplace, which replaced HACS in Home Assistant 2026.11. It also warns that
  installing a TrueNAS update reboots the NAS.

### Security

- Credentials of cloud sync and replication tasks no longer reach Home Assistant.
- The debug log and diagnostics hide more: secrets, and free-text fields that can hold
  them. The API key forms mask the key, and Reconfigure no longer sends it to the browser.
- Actions no longer run on the wrong entity. `pool_scrub_stop` on the uptime sensor,
  for one, used to shut TrueNAS down.

### Fixed

- A TrueNAS that stopped answering blocked the integration: requests now give up after
  150 seconds, and entities become unavailable instead of showing old data.
- Reconfigure no longer breaks on Home Assistant 2026.12, keeps what was entered after
  an error, and no longer reloads the entry twice.
- The forms give the right error for a refused connection, an unreachable host, an
  unknown name and a server that is not a websocket.
- Connections are no longer left open after a failed login, setup or reload.
- The uptime sensor no longer changes state on every update.
- An empty **System** device left by renaming TrueNAS can now be deleted.
- On TrueNAS 25.04, stopping a VM no longer cuts its power immediately.

## [2.1.0b3] - 2026-11-05

### Changed

- **Sensors without a value now show as unknown instead of 0.** This applies to CPU
  temperature, CPU usage, load, memory, ARC size, network traffic, uptime, and the
  temperature of a disk that TrueNAS reports none for. So a virtual TrueNAS shows an
  unknown CPU temperature, not 0 °C. **Automations that compare these sensors with a
  number do not trigger on unknown, so check any that relied on 0.** A 0 that TrueNAS
  really reports stays 0, and if a query fails the last values stay, as before.
- **A lost connection now logs one message, and one when it is back.** It used to log up
  to three, from different places. The cause of the failure is now in the debug log, and
  the forms no longer log an error that they already show.
- `websockets` is now pinned to 17.4, instead of any version from 15.0.1 on.
- The README now explains installing, testing pre-releases and removing through the
  Marketplace, which replaced HACS in Home Assistant 2026.11, and warns that installing a
  TrueNAS update reboots the NAS.

### Fixed

- The errors of a rejected API key and of a failed update are now translated, which
  also fixes the "TrueNas" typo in the log.
- The uptime sensor no longer changes state on every update. Its time went back and
  forth by a second, without any reboot, which also filled the history. A real reboot
  still updates it.
- An empty **System** device that stays behind after renaming TrueNAS can now be deleted.
- The setup and Reconfigure forms now give the right error. A refused connection gave a
  generic message, and with a port such as 8404 even "API not found", because the
  errors were recognized by text that never appeared in them or that held the address.
  A name that does not resolve, a host that cannot be reached and a server that is not
  a websocket now each get their own message.

## [2.1.0b2] - 2026-11-05

### Security

- The debug log showed text fields in full, because it hid values by field name
  only. An app's notes, for one, can list its default credentials. It now hides
  app notes, descriptions and comments, environment variables, command-line
  arguments, job output and alert text. Diagnostics hide them too. Text in a
  field the integration does not know about can still reach the debug log, so
  check a log before sharing it.
- Diagnostics also hide the names of cron job switches, which repeat the job's
  description.
- The setup, Reconfigure and reauthentication forms now mask the API key.
  Reconfigure no longer sends the stored key to the browser: leave the field
  empty to keep it.
- **An action now runs only on entities it is meant for.** Actions used to run a
  method of the same name on whatever entity they targeted, so
  `truenas_link.cloudsync_abort` or `pool_scrub_stop` on the uptime sensor shut
  TrueNAS down, and `vm_stop` on a service stopped that service. These calls now give
  an error and send nothing to TrueNAS. An automation that relied on one needs the
  right action.

### Added

- New datasets, VMs, containers, apps, disks, tasks and cron jobs get their entities
  without a reload.

### Changed

- **TrueNAS Link now requires Home Assistant 2026.11 or later.** On an older
  version, stay on 2.0.1 until you can update Home Assistant. Note that 2.0.1's
  Reconfigure stops working on Home Assistant 2026.12.
- **Actions now always stay available, and are refused on read-only entries.**
  They used to disappear from Home Assistant when no entry had Administrator
  access. They are now registered once for the integration, so automations using
  them still validate when TrueNAS is unreachable. Calling one on a read-only entity
  gives an error and sends nothing to TrueNAS. If the target's entry is not loaded,
  Home Assistant does nothing, and logs that the entity is not available.
- **Entity names are now translated**, into Italian, Portuguese (Brazil), Russian,
  Slovak and Spanish, so they may look different in your language. Forms and errors
  are now complete in these languages. Entity IDs do not change, in any language.
  Names you gave to entities yourself stay. Icons moved to `icons.json`, so the
  `icon` attribute is gone from these entities' state: templates that read it need
  another source.
- **Entities of items deleted from TrueNAS are now removed, which loses their
  customizations.** An item that TrueNAS stops listing becomes unavailable at once,
  and its entities are removed after about an hour (60 successful updates). If it
  comes back, it gets the same entity ID. A failed query or an empty list never
  counts, so Docker restarting or a pool that is not imported yet removes nothing,
  and neither do the datasets of a pool that is gone. What an empty list leaves
  behind, such as the last VM, can be removed by deleting its device.
- **The access level has moved from Reconfigure to Configure**, in the integration's
  menu. The name and the access level are now options of the entry, because only the
  host, the API key and Verify SSL are needed to connect. Existing entries are
  migrated at startup, and keep their name, access level and entity IDs.
  **After this, going back to an older version needs the entry to be added again:**
  an older version refuses to load the migrated entry, so a read-only entry can never
  turn into an Administrator one by accident.
- **The setup form no longer asks for a name.** The first entry is named `TrueNAS`,
  later ones take the hostname of their system. Existing entries keep their name and
  entity IDs. This changes what happens if you remove an entry with a name of your
  own and add it again: its entities get new IDs, so update what uses them. Renaming
  an entry in Home Assistant now survives Reconfigure, and never changes entity IDs.
- **The same TrueNAS system can no longer be added twice**, whatever its name or
  address. Reconfigure and reauthentication refuse an address or key that leads
  to another system, and still accept a new address for the same one. Existing
  entries get their system's id at startup. If you already have two entries for
  one system, both keep working and the log says so: remove one if you do not need
  it.

### Fixed

- A query that TrueNAS left without an answer logged a warning on every update. It is
  now logged once, and again when the query works.
- Polling and actions no longer use a thread of Home Assistant's pool: the
  connection to TrueNAS is now asynchronous. Behavior stays the same, and cancelling
  an action, such as an automation restarting, closes the connection, so its late
  answer cannot be taken for the answer to the next request.
- Every entity went unavailable if reading the boot pool failed once.
- Datasets no longer vanish from the data when their query fails, which made their
  entities fail on the next update.
- The link to TrueNAS on the System device now uses HTTPS, the only protocol the
  integration uses to reach it.
- A method that TrueNAS refuses no longer writes an error to the log on every
  update. It is logged once, again if the reason changes, and a message says when
  the method works again.

## [2.1.0b1] - 2026-11-05

Pre-release for testing ahead of 2.1.0. It has not been tested on a real TrueNAS
system yet.

### Before you upgrade

Existing entries keep working with their current settings, including their
access level and Verify SSL. There is nothing to do first, but two things now
behave differently:

- **Actions can now fail with a visible error, so an automation can stop where
  it used to carry on.** Until now, a failed action only wrote to the log or did
  nothing. It is now an error when TrueNAS refuses the action, cannot be reached
  or reports that the operation failed, and when the action does not apply, such
  as starting a running VM or a scrub during a resilver. If a step of an
  automation or script may fail without stopping the rest, add
  `continue_on_error: true` to it. A reboot or shutdown does not count as failed
  if the NAS stops answering or closes the connection while going down. Actions
  that start a job, such as a cloud sync or an app start, only report failures in
  starting it: a job that fails later is not reported as a failed action.
- **Verify SSL is now on by default, for new entries only.** Existing entries
  keep their setting. If TrueNAS uses a self-signed certificate, turn it off when
  adding the entry: the error message now says so.

### Added

- **Access level** option on the setup and Reconfigure forms: Administrator
  or Read-only. With Read-only, all entities keep working, update entities
  have no install button, actions are no longer offered, and cron job
  switches are removed. New entries start as Read-only; existing entries
  stay on Administrator.
- Reauthentication: when TrueNAS rejects the API key, Home Assistant asks for
  a new one instead of retrying forever. The new key is tested before it is
  saved.
- **Alerts** sensor and **Critical alerts** binary sensor, with the messages
  as an attribute.
- **Reboot required** binary sensor, with the reasons as an attribute.
- For each pool: **scan** sensor (idle, scrubbing, paused or resilvering),
  **last scrub** sensor and **errors** sensor (ZFS read, write and checksum
  errors).
- `pool_scrub_start`, `pool_scrub_pause` and `pool_scrub_stop` actions.
- `replication_run` action.
- A switch per cron job to enable or disable it. It is disabled by default
  and needs Administrator access.
- **Security** section in the README.

### Changed

- TrueNAS Link is now in the HACS default repositories: search for it in
  HACS, without adding a custom repository. The README is updated to match.

### Security

- Cloud sync and replication tasks are now read with only the fields the
  integration uses, so their credentials, encryption password and encryption
  key do not reach Home Assistant, not even its debug log.
- The debug log now hides secrets in everything TrueNAS sends or receives.
- Diagnostics now also hide the hostname, the network interfaces' MAC
  addresses, and those secrets.

### Fixed

- On TrueNAS 25.04, stopping a VM cut its power immediately. It now gets 60
  seconds to shut down cleanly. If it does not, it keeps running.
- A TrueNAS that kept the connection up but stopped answering blocked the
  integration indefinitely: entities stayed available with old data, and
  actions waited without an end. Requests now give up after 150 seconds.
- Entities could also stay available with old data when the connection dropped
  during an update. In both cases the update now fails, entities become
  unavailable, and the next update reconnects.
- Reconfigure would have failed from Home Assistant 2026.12, which no longer
  accepts an update listener together with a config flow that reloads. The
  integration has no options flow, so the listener is gone, and an entry can no
  longer reload twice after Reconfigure.
- Connections to TrueNAS were left open, each with its own threads, after a
  rejected login, the connection test of the setup and Reconfigure forms, a
  failed setup, and an unload or reload.
- `cloudsync_run` and `cloudsync_abort` crashed with a `TypeError` when the
  task could not be read, or had never run.
- A failed update install no longer leaves an empty job id behind.
- The setup and Reconfigure forms showed an empty error when TrueNAS accepted
  the connection but did not answer, or for any failure the integration did
  not recognize. A timeout now gets its own message, and everything else a
  general "could not connect" one.
- Reconfigure forgot what was entered when the connection test failed, and
  showed the stored values again.
- The 2.0.0 upgrade steps (README and changelog) told 1.x users to update
  the integration in HACS. That fails, because HACS keeps the old domain:
  the download and the repository refresh stop with "No manifest.json file
  found custom_components/truenas/manifest.json". The steps now say to
  remove TrueNAS Link in HACS (three-dot menu → **Remove**, which also
  deletes `config/custom_components/truenas/`) and download it again.

### Development

- Fixed the open CodeQL code scanning alerts: the platforms pass their
  entity descriptions and services to the shared entity setup explicitly
  instead of through module imports it looked up at runtime, an unused
  import is gone, and third-party GitHub Actions are pinned to commit SHAs.
- Tests work with `DeviceInfo` as a dataclass (Home Assistant 2026.11).

## [2.0.1] - 2026-11-04

### Fixed

- Connecting and logging in to TrueNAS no longer runs on the Home
  Assistant event loop. While TrueNAS was slow or unreachable, the whole
  Home Assistant instance could stall until the connection timed out.
- The target picker of every action now lists TrueNAS Link entities. Since
  2.0.0 it offered the upstream integration's entities, or nothing.
- With **Verify SSL** on, connections no longer always fail with
  `certificate_verify_failed`. The integration now uses Home Assistant's
  SSL contexts, which load the trusted CA certificates.

## [2.0.0] - 2026-11-04

The integration is now called **TrueNAS Link** and uses its own domain,
`truenas_link`, instead of `truenas`, which belongs to the upstream
integration. It can now be installed next to upstream, and it can be
submitted to the HACS default repositories.

### Before you upgrade

**This release does not update an existing setup in place.** Home
Assistant cannot move config entries from one domain to another, so every
TrueNAS system has to be added again. Follow these steps in order, so the
entities come back with the same entity IDs and keep their history,
statistics, dashboards and automation triggers:

1. Note the name of each entry in **Settings → Devices & services →
   TrueNAS** (`TrueNAS` unless you changed it).
2. Delete those entries **before** updating.
3. In HACS, open **TrueNAS Link** → three-dot menu → **Remove** (this
   also deletes `config/custom_components/truenas/`), then download it
   again from HACS. Do not use **Update**: HACS keeps the old domain, and
   the download fails with "No manifest.json file found
   custom_components/truenas/manifest.json".
4. Restart Home Assistant.
5. Add **TrueNAS Link** with the same name, host and API key.
6. Rename the actions in automations and scripts from `truenas.*` to
   `truenas_link.*`, for example `truenas.vm_start` to
   `truenas_link.vm_start`.

The README has the same steps, and also covers switching from the upstream
integration or running both side by side.

### Changed

- **Domain renamed from `truenas` to `truenas_link`.** The integration
  files are installed in `custom_components/truenas_link/`, all actions
  are called `truenas_link.<action>`, and the debug logger is
  `custom_components.truenas_link`. Entity IDs are unchanged when the entry
  is added again with the same name (see Before you upgrade).
- **Display name is "TrueNAS Link"** in Home Assistant and HACS. Devices
  are still named after the entry ("TrueNAS" by default).
- **Release asset renamed to `truenas_link.zip`.** For manual
  installation, extract it into `config/custom_components/truenas_link/`.

## [1.5.3] - 2026-11-04

### Fixed

- Home Assistant logged that the integration "calls
  `device_registry.async_get_or_create` with a deprecated `via_device`
  parameter" (stops working in Home Assistant 2027.8). Devices are now linked
  to the TrueNAS System device by its device id on Home Assistant 2026.8 and
  later, and as before on older releases.
- The System device is now registered before any other TrueNAS device, so
  Disks, VMs, Apps and the other devices are always shown under it, whatever
  order Home Assistant sets the platforms up in.

### Development

- Tests check device info against the installed Home Assistant's own
  device info keys and deprecations, on both CI Home Assistant versions.

## [1.5.2] - 2026-11-04

### Removed

- CPU usage sensor attributes `system`, `user`, `nice`, `idle`, `iowait`
  and `softirq`, and memory usage sensor attributes `cached` and
  `buffered`. TrueNAS does not report these values, so they were always 0.

### Fixed

- The "ARC size" sensor always reported 0. The integration now reads the
  `size` entry of the ARC size reporting graph, the name TrueNAS uses on
  25.04, 25.10 and 27.0.
- The memory usage sensor's `used` attribute was always 0. It now shows
  total minus available memory.
- Home Assistant warned that the integration "sets an invalid entity ID:
  'update.truenas_system_'" (an error from Home Assistant 2027.2). The
  system update entity keeps its existing id, `update.truenas_system`.
- Devices no longer use the `default_name`, `default_model` and
  `default_manufacturer` device info keys, which Home Assistant removes
  in 2027.9.
- System statistics: the reporting time window was inverted, and the
  fallback for a graph that TrueNAS cannot serve never worked. Now one
  failing graph (for example CPU temperature on some hardware, or one
  network interface) is skipped and the other statistics still update,
  instead of all of them being lost.

### Development

- Tests now cover system statistics with realistic
  `reporting.netdata_get_data` payloads for every graph the integration
  reads (ARC size, CPU, CPU temperature, load, memory and interfaces),
  the per-graph fallback, entity ids and device info.

## [1.5.1] - 2026-11-04

### Removed

- Leftover `jail_start`, `jail_stop` and `jail_restart` action definitions.
  Jails were a TrueNAS CORE feature; the integration never registered these
  actions, so they could not be called.

### Fixed

- On TrueNAS 25.10 and later the integration never finished setting up and
  stayed in "setup retry" ("TrueNas Disconnected"), logging
  `unable to fetch data "update.status" (argument of type 'NoneType' is not
  a container or iterable)`. JSON-RPC errors are now read from the
  top-level `error` member of the response, as the protocol defines,
  instead of from inside the method result, where `update.status` always
  returns `"error": null`. A failed API call is logged with TrueNAS' reason
  and no longer drops the connection.

### Development

- Added a pytest suite, run in CI against both the oldest supported and the
  latest Home Assistant release. It covers JSON-RPC response handling and
  the TrueNAS 25.10+ update check.

## [1.5.0] - 2026-11-04

First release of this fork, [anto294/homeassistant-truenas](https://github.com/anto294/homeassistant-truenas),
distributed as a HACS custom repository. It builds on
[tomaae/homeassistant-truenas](https://github.com/tomaae/homeassistant-truenas)
and includes all upstream changes since its last stable release, 1.3.1
(the unreleased 1.4 work and the 1.4 betas), listed under
[Included from upstream](#included-from-upstream).

The integration now detects the TrueNAS version on every update and uses the
API methods of that release, so it works on TrueNAS 25.04, 25.10 and 27.0 and
keeps working after an in-place TrueNAS upgrade without reconfiguration.

### Before you upgrade

- **TrueNAS 25.04 or later is required.** The integration only uses the
  versioned JSON-RPC 2.0 websocket API (`wss://<host>/api/current`), which
  TrueNAS introduced in 25.04. TrueNAS CORE and SCALE releases before 25.04
  are no longer supported.
- **Home Assistant 2024.11.0 or later is required.** HACS will not offer the
  update on older Home Assistant releases.
- **Switching from the upstream integration:** both use the `truenas`
  domain, so only one can be installed. Remove the upstream integration from
  HACS (this only deletes its files), add this repository as a custom
  repository, download it and restart Home Assistant. Config entries,
  entities and their IDs are kept. See the README for step-by-step
  instructions.
- **Pool usage values change.** The pool usage percentage was reporting
  free space instead of used space; it now reports used space (see Fixed).
  Review automations or alerts that use it.
- **Stopping a VM is now a graceful shutdown.** `vm_stop` asks the guest to
  shut down and only forces it off after the VM's configured shutdown
  timeout, instead of powering it off immediately.

### Added

- **Containers on TrueNAS 27.0.** TrueNAS 27.0 manages LXC containers
  through a new `container.*` API. Each container gets a binary sensor in a
  new "Containers" device, on while it is running, with description,
  autostart, CPU set, memory limit and status attributes.
- **`container_start` and `container_stop` actions.** Both check the live
  container state first. `container_stop` requests a clean shutdown and only
  forces it after the container's shutdown timeout.
- **Support for TrueNAS 25.10 and 27.0** for system update checks, system
  update installation, virtual machines and dataset snapshots, which had
  stopped working on those releases (see Fixed).
- **Italian translation** of the configuration and reconfiguration flows and
  of all connection error messages.
- **Brand icon and logo shipped with the integration**
  (`custom_components/truenas/brand/`), so Home Assistant shows the TrueNAS
  icon without relying on the central brands repository.
- **Integration category** "Computers & network > NAS & servers" and
  network connectivity in the manifest, used by Home Assistant to classify
  the integration.

### Changed

- **TrueNAS version detection.** The version is parsed from any release
  string (for example `25.10.1`, `25.10-RC.1`, `27.0.0-BETA.1` or
  `TrueNAS-SCALE-24.10.2`) and re-checked on every update, so the right API
  methods are used immediately after a TrueNAS upgrade. Pre-release version
  strings previously broke the system information update entirely.
- **`vm_start` honours the `overcommit` option.** It was accepted by the
  action but ignored on TrueNAS 25.04.
- **`vm_stop` is a graceful shutdown** with a forced power-off after the
  VM's shutdown timeout (see Before you upgrade).
- **Repository links.** The integration's documentation and "Report issue"
  links in Home Assistant and HACS now point to this repository.
- **README rewritten** for this fork: installation through HACS (including
  a My Home Assistant button), switching from upstream, tables of all
  entities and actions with their parameters, supported TrueNAS versions and
  the API methods used on each, Apps, the Verify SSL option, reconfiguration
  and diagnostics. Claims about jails and TrueNAS CORE, which are not
  supported, were removed.

### Fixed

- **System update check on TrueNAS 25.10+.** `update.check_available` was
  removed in 25.10, so the update entity never reported a new TrueNAS
  version. The integration now uses `update.status` on 25.10 and later.
- **Installing a TrueNAS update from Home Assistant on 25.10+.**
  `update.update` no longer starts an upgrade on 25.10, so installing did
  nothing. The integration now uses `update.run`, and installation progress
  is still reported.
- **Virtual machines on TrueNAS 25.10+.** 25.10 removed the
  `virt.instance.*` API used by 25.04, so VM sensors disappeared and
  `vm_start`/`vm_stop` failed. VMs are now read and controlled through
  `vm.*` on 25.10 and later. Entity IDs are unchanged for users coming from
  25.04.
- **Dataset snapshots on TrueNAS 25.10+.** The `dataset_snapshot` action
  failed because `zfs.snapshot.create` was removed; it now uses
  `pool.snapshot.create`.
- **System statistics on TrueNAS 27.0.** When TrueNAS returned no samples
  for a reporting window, the whole statistics update failed and CPU, load,
  memory, temperature, network and ARC sensors stopped updating. Missing
  samples are now handled; CPU temperature ignores sensors without a value.
- **Memory reported as 100 % used during reporting gaps.** When TrueNAS
  had no memory samples, free memory dropped to 0 and usage jumped to 100 %,
  which could trigger automations. The last known memory values are now
  kept.
- **Apps shown as "unknown" instead of "up to date".** TrueNAS reports no
  latest version for apps that are up to date (and, on 27.0, when the
  catalog cannot be checked). The app update entity now reports the
  installed version in that case.
- **Entities failing after a temporary connection error.** A failed VM or
  container query (for example a network timeout) emptied their data, which
  raised errors and stopped the update of every entity after them. The last
  known data is now kept until the next successful query.
- **VM memory shrinking to 0 GiB on TrueNAS 25.04** after a failed query,
  caused by the memory conversion being applied again to already converted
  values.
- **Pool usage percentage** reported free space instead of used space.
- **Wrong minimum Home Assistant version.** HACS allowed installing the
  integration on Home Assistant 2024.3 to 2024.10, where it failed to load.
  HACS now requires 2024.11.0.

### Included from upstream

Changes made in tomaae/homeassistant-truenas after 1.3.1, released upstream
only as 1.4 betas or not released yet:

- New JSON-RPC 2.0 websocket API client, replacing the REST API, for
  TrueNAS 25.04 and later. Support for older TrueNAS versions was removed.
- Reconfigure option to change the host, API key or SSL verification of an
  existing entry without removing it.
- Detailed connection errors in the setup and reconfigure flows: DNS
  resolution, certificate verification, TLS handshake, HTTP request and
  "websocket not supported" errors. Connection errors are logged once
  instead of on every update.
- Reconnection when TrueNAS is offline while Home Assistant starts, and
  automatic disconnect and reconnect after API failures.
- App update entities: show and install app updates, with progress while an
  update is running. Pending updates are no longer reported for stopped
  apps.
- Fixed app start and stop actions.
- Updated VM and app attributes and fixed the VM state for the new API.
- Larger maximum websocket message size for big TrueNAS systems.
- Xen and Hyper-V are recognised as hypervisors in the "virtual machine"
  system attribute.
- Translation updates.

### Development

- CI rebuilt with separate lint (black, flake8, JSON), security (bandit),
  hassfest and import jobs. The import job loads every module on both the
  minimum supported Home Assistant (2024.11.0) and the latest release.
- HACS validation, CodeQL (v4, security-and-quality queries), stale and
  lock workflows updated to current action versions; Dependabot keeps
  GitHub Actions up to date.
- Release workflow rebuilt: it validates the tag, sets the manifest version
  and attaches `truenas.zip`, which HACS installs from. Release notes come
  from this changelog.

[Unreleased]: https://github.com/anto294/homeassistant-truenas/compare/v2.3.0...HEAD
[2.3.0]: https://github.com/anto294/homeassistant-truenas/compare/v2.2.2...v2.3.0
[2.3.0b5]: https://github.com/anto294/homeassistant-truenas/compare/v2.3.0b4...v2.3.0b5
[2.3.0b4]: https://github.com/anto294/homeassistant-truenas/compare/v2.3.0b3...v2.3.0b4
[2.3.0b3]: https://github.com/anto294/homeassistant-truenas/compare/v2.3.0b2...v2.3.0b3
[2.3.0b2]: https://github.com/anto294/homeassistant-truenas/compare/v2.3.0b1...v2.3.0b2
[2.3.0b1]: https://github.com/anto294/homeassistant-truenas/compare/v2.2.2...v2.3.0b1
[2.2.2]: https://github.com/anto294/homeassistant-truenas/compare/v2.2.1...v2.2.2
[2.2.1]: https://github.com/anto294/homeassistant-truenas/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/anto294/homeassistant-truenas/compare/v2.1.0...v2.2.0
[2.2.0b3]: https://github.com/anto294/homeassistant-truenas/compare/v2.2.0b2...v2.2.0b3
[2.2.0b2]: https://github.com/anto294/homeassistant-truenas/compare/v2.2.0b1...v2.2.0b2
[2.2.0b1]: https://github.com/anto294/homeassistant-truenas/compare/v2.1.0...v2.2.0b1
[2.1.1b1]: https://github.com/anto294/homeassistant-truenas/compare/v2.1.0...v2.1.1b1
[2.1.0]: https://github.com/anto294/homeassistant-truenas/compare/v2.0.1...v2.1.0
[2.1.0b3]: https://github.com/anto294/homeassistant-truenas/compare/v2.1.0b2...v2.1.0b3
[2.1.0b2]: https://github.com/anto294/homeassistant-truenas/compare/v2.1.0b1...v2.1.0b2
[2.1.0b1]: https://github.com/anto294/homeassistant-truenas/compare/v2.0.1...v2.1.0b1
[2.0.1]: https://github.com/anto294/homeassistant-truenas/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/anto294/homeassistant-truenas/compare/v1.5.3...v2.0.0
[1.5.3]: https://github.com/anto294/homeassistant-truenas/compare/v1.5.2...v1.5.3
[1.5.2]: https://github.com/anto294/homeassistant-truenas/compare/v1.5.1...v1.5.2
[1.5.1]: https://github.com/anto294/homeassistant-truenas/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/anto294/homeassistant-truenas/releases/tag/v1.5.0
