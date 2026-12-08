<p align="center">
  <img src="brand/icon@2x.png" alt="Wake Core" width="128">
</p>

# Wake Core for Home Assistant

I was looking for an alarm clock for Home Assistant that is dead simple to use, but lets me configure basically everything. The catch: I'm a heavy sleeper. My phone alarm has never woken me up, I just turn it off in my sleep and have no memory of it. So I need an alarm that escalates: lights, music, a sarcastic AI voice and, when all else fails, a robot vacuum sent into the bedroom. No existing integration could do that, so Wake Core happened.

<p align="center">
  <img src="assets/screenshots/card.png" alt="The Wake Core card with a list of alarms" width="456">
  <img src="assets/screenshots/edit-alarm.png" alt="Editing an alarm in the Wake Core card" width="300">
</p>

<sub>The screenshots come from my Home Assistant, which runs in Polish. The card follows the Home Assistant language, with English built in.</sub>

Wake Core is an alarm clock for Home Assistant. Set as many alarms as you like, repeat them on chosen days, snooze them, and react to every ring with your own automations.

Wake Core is the engine only. It decides when an alarm rings, how long it rings, when it rings again and when it gives up. What happens during a ring is up to you: a popup on a tablet, an announcement from a voice assistant, lights, music or all of them. Wake Core fires events and you build the wake-up flow you want on top of them.

## Features

- **Any number of alarms**, each with a name, time and repeat: one-time (optionally on a date), every day, weekdays, weekends or any set of days.
- **Skip next**: skip a single occurrence, for example a day off, without turning the alarm off.
- **Snooze and repeat built in**: a ring lasts a set time. If nobody reacts, the alarm pauses and rings again. After the maximum number of rings it gives up and reports a missed alarm.
- **Events for automations**: `ringing`, `snoozed`, `dismissed` and `missed`, with the attempt number, reason and source.
- **Tags**: label alarms, for example `gentle` or `urgent`, and let automations filter on them.
- **Optional built-in sound**: play media on a media player on every ring, stopped on snooze and dismiss.
- **Lovelace card**: an alarm list in the style of a phone alarm app, with editing, snooze and dismiss. It is installed with the integration, with no extra resource to add.
- **Services** to create, change, delete, snooze, dismiss and skip alarms, from scripts or a voice assistant.
- **Robust timing**: survives restarts mid-ring, catches up on an alarm missed during a short restart and handles DST changes.

## Requirements

Home Assistant 2026.3 or newer.

## Installation

### HACS

1. In HACS, open the menu in the top right and choose **Custom repositories**.
2. Add `https://github.com/SmolinskiP/ha-wake-core` with the category **Integration**.
3. Install **Wake Core** and restart Home Assistant.

### Manual

Copy `custom_components/wake_core` into the `custom_components` folder of your Home Assistant configuration and restart Home Assistant.

## Setup

Go to **Settings → Devices & services → Add integration** and add **Wake Core**. Wake Core is set up once and holds all your alarms.

Add alarms in any of these ways:

- On the Wake Core integration page, choose **Add alarm**. Edit an alarm with its **Reconfigure** option.
- From the Wake Core card.
- With the `wake_core.create` service.

## The card

```yaml
type: custom:wake-core-card
title: Alarms   # optional
tag: gentle     # optional, show only alarms with this tag
show_add: true  # optional, show the add button
```

The card lists all alarms with their next ring. You can turn alarms on and off, add and edit them, and snooze or dismiss a ringing alarm. The card follows the Home Assistant language, with English and Polish built in.

## How an alarm rings

```
idle ──scheduled time──▶ ringing ──ring_duration passes──▶ snoozed ──repeat_interval──▶ ringing (attempt + 1) …
                           │                                  │
                           ├── snooze ──▶ snoozed (snooze_minutes)
                           └── dismiss ─────────────┴────────▶ idle (dismissed)
after max_attempts unanswered rings ──▶ idle (missed)
```

| Setting | Default | Meaning |
|---|---|---|
| Ring duration | 3 min | How long one ring lasts before it counts as unanswered. |
| Pause after a ring | 0 | Pause before ringing again. With 0 the next ring starts right away, so every ring duration brings a new `ringing` event. |
| Snooze | 9 min | Length of a manual snooze. |
| Maximum rings | 10 | After this many rings the alarm stops and fires `missed`. |

The attempt counter counts every ring of the current wake-up, including rings after a manual snooze.

When an alarm ends, it is scheduled for its next day. A one-time alarm turns itself off.

If Home Assistant was down at the alarm time, the alarm still rings when Home Assistant starts within 10 minutes of it. Later than that, Wake Core fires `missed` with the reason `overdue` instead. An alarm that was ringing during a restart continues where it stopped, and its sound starts again.

Skipping is a one-shot: after the skipped occurrence has passed, the alarm runs normally again. Changing the time or days of an alarm cancels a pending skip.

Adding, editing and deleting alarms takes effect immediately, without reloading the integration, so a ringing alarm is never interrupted by changes to other alarms.

## Entities

For every alarm, grouped in a device named after the alarm:

| Entity | Description |
|---|---|
| `switch.<alarm>` | Turns the alarm on or off. Its attributes hold the full configuration and state: `alarm_id`, `name`, `status` (`idle`, `ringing`, `snoozed`), `attempt`, `next_trigger`, `occurrence`, `skip_next`, `time`, `days`, `date`, `tag` and the ring and sound settings. |
| `event.<alarm>_event` | Event entity with the event types `ringing`, `snoozed`, `dismissed` and `missed`. |

For all alarms together:

| Entity | Description |
|---|---|
| `sensor.wake_core_next_alarm` | When the next alarm rings, with `alarm_id`, `name` and `tag` attributes. |
| `binary_sensor.wake_core_ringing` | On while any alarm rings. The `alarm_ids` attribute lists the ringing alarms. |

## Events

Wake Core fires these events on the Home Assistant event bus:

| Event | When |
|---|---|
| `wake_core_ringing` | An alarm starts ringing, on every attempt. |
| `wake_core_snoozed` | A ring ended unanswered or someone snoozed the alarm. |
| `wake_core_dismissed` | Someone turned the alarm off, or it was disabled or deleted while active. |
| `wake_core_missed` | Nobody reacted within the maximum number of rings, or the alarm time passed while Home Assistant was down. |

Every event carries:

| Field | Description |
|---|---|
| `alarm_id` | ID of the alarm. |
| `name` | Name of the alarm. |
| `tag` | Tag of the alarm, or `null`. |
| `attempt` | Number of the current ring, starting at 1. |
| `reason` | `scheduled`, `snooze_end` or `timeout` for `ringing`. `timeout` or `manual` for `snoozed`. `manual`, `disabled` or `removed` for `dismissed`. `max_attempts` or `overdue` for `missed`. |
| `source` | Who snoozed or dismissed the alarm, as passed to the service, for example `card` or `voice`. |
| `occurrence` | The scheduled time of this wake-up. |

The same data is available on the event entity of the alarm. When a ringing alarm is deleted, its event entity is removed with it, so use the `wake_core_dismissed` bus event to react to that case.

## Services

| Service | Fields |
|---|---|
| `wake_core.create` | `name`, `time` and optionally `days`, `date`, `tag`, `ring_duration` (1–7200 s), `repeat_interval` (0–7200 s), `snooze_minutes` (1–120), `max_attempts` (1–100), `media_player`, `media_content_id`, `media_content_type`, `volume` (0–100). Returns `alarm_id`. |
| `wake_core.update` | `alarm_id` and any field of `create`. Fields left out stay unchanged and `null` clears an optional field. |
| `wake_core.delete` | `alarm_id` |
| `wake_core.snooze` | `alarm_id` (empty snoozes every ringing alarm), `minutes`, `source` |
| `wake_core.dismiss` | `alarm_id` (empty dismisses every ringing or snoozed alarm), `source` |
| `wake_core.skip_next` | `alarm_id`, `skip` (`true` skips the next occurrence, `false` cancels the skip) |

`days` takes `mon`, `tue`, `wed`, `thu`, `fri`, `sat` and `sun`. An empty list makes a one-time alarm.

```yaml
action: wake_core.create
data:
  name: Work
  time: "06:45"
  days: [mon, tue, wed, thu, fri]
  tag: urgent
```

## Example: a wake-up flow

This example shows a popup on a wall tablet with [browser_mod](https://github.com/thomasloven/hass-browser_mod) on every ring, lets a voice assistant speak more firmly with each attempt, and runs a morning routine after dismiss.

```yaml
automation:
  - alias: Wake-up ring
    triggers:
      - trigger: event
        event_type: wake_core_ringing
    actions:
      - action: browser_mod.popup
        data:
          browser_id: bedroom_tablet
          title: "{{ trigger.event.data.name }}"
          content: "Time to get up! (ring {{ trigger.event.data.attempt }})"
          dismissable: false
          right_button: "I'm up!"
          right_button_action:
            action: wake_core.dismiss
            data:
              alarm_id: "{{ trigger.event.data.alarm_id }}"
              source: tablet
      - action: tts.speak
        target:
          entity_id: tts.home_assistant_cloud
        data:
          media_player_entity_id: media_player.bedroom
          message: >
            {% if trigger.event.data.attempt == 1 %}Good morning, time to get up.
            {% else %}This is ring number {{ trigger.event.data.attempt }}. Up, now!{% endif %}

  - alias: Wake-up done
    triggers:
      - trigger: event
        event_type: wake_core_dismissed
    actions:
      - action: browser_mod.close_popup
        data:
          browser_id: bedroom_tablet
      - action: script.morning_routine

  - alias: Wake-up missed
    triggers:
      - trigger: event
        event_type: wake_core_missed
    actions:
      - action: notify.mobile_app_phone
        data:
          message: "Nobody got up for {{ trigger.event.data.name }}."
```

The popup is sent again on every ring, so it comes back even when the tablet reloaded in between.

To react only to some alarms, add a condition on the tag:

```yaml
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.tag == 'gentle' }}"
```

More complete automations are in [EXAMPLES.md](EXAMPLES.md).

## How I use it

My own wake-up flow, for alarms tagged `morning`. Every ring shows a popup with **I'm up!** and **Snooze** on the bedroom tablet, plays a metal playlist on an Echo Dot and lets an AI voice (Claude through `ai_task`, spoken by [GLaSSIST](https://github.com/SmolinskiP/GLaSSIST)) say something. The first ring gets a gentle good morning. By ring five the voice has no mercy left.

| Ring | Bedroom lights | Volume | Extra |
|---|---|---|---|
| 1 | 1%, warm | 10% | blinds go up |
| 2 | 30%, warm | 30% | |
| 3 | 100%, warm | 60% | |
| 4 | 100%, cold white | 80% | |
| 5 | flashing | 90% | the robot vacuum is sent to clean the bedroom |
| 6 | flashing | 100% | |
| 7+ | flashing | 100% | critical push on my iPhone, which ignores silent mode |

Before every step the automation checks that the alarm is still ringing, so pressing **I'm up!** stops the escalation right away. After that the vacuum goes back to its dock, the volume returns to what it was before, and the voice says good morning and reads today's weather forecast. A snooze earns one short, slightly grumpy comment. A missed alarm sends a notification to my phone.

With a ring duration of 3 minutes and no pause, the vacuum shows up 12 minutes after the alarm time. Plenty of time to get up. In theory.

And there's coffee. Ten minutes before a `morning` alarm my PC monitor wakes up, the coffee machine starts and the radio comes on. Eight minutes later the machine turns off and the speaker announces that coffee is ready, with a Polish rhyme that loses everything in translation. This only works if I loaded the machine the evening before and confirmed it in Home Assistant. If I didn't, the speaker explains at 5 a.m. what I should have done last night.

All of it, cleaned up so it works outside my house, is in [EXAMPLES.md](EXAMPLES.md): the escalation, snooze and after-wake automations, coffee and sunrise before the alarm, skipping days off, a bedside button and setting alarms by voice.

## Development

The scheduling engine (`engine.py`, `models.py`, `schedule.py`) is pure Python without Home Assistant imports, so it can be tested on its own:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
```

## License

MIT
