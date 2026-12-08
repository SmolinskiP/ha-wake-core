# Wake Core examples

Wake Core only decides when an alarm rings. Everything fun happens in automations. This file collects the ones I use, cleaned up so they work outside my house. Swap the entity IDs for yours and you're good to go.

- [Things worth knowing first](#things-worth-knowing-first)
- [An escalating wake-up](#an-escalating-wake-up)
- [A grumpy comment on snooze](#a-grumpy-comment-on-snooze)
- [After I'm up](#after-im-up)
- [Nobody got up](#nobody-got-up)
- [Coffee before the alarm](#coffee-before-the-alarm)
- [Sunrise before the alarm](#sunrise-before-the-alarm)
- [Skip the alarm on days off](#skip-the-alarm-on-days-off)
- [A bedside button](#a-bedside-button)
- [Setting alarms by voice](#setting-alarms-by-voice)
- [Alarms off while you're away](#alarms-off-while-youre-away)

## Things worth knowing first

- Every ring fires `wake_core_ringing` with `attempt` 1, 2, 3 and so on. You don't need loops or `wait_for_trigger`: one automation triggered by the event and a `choose` on the attempt number give you an escalation for free.
- Filter by `tag` in the trigger (`event_data: {tag: morning}`), so a nap alarm doesn't send the vacuum after you.
- The ID of an alarm is in the `alarm_id` attribute of its switch: `{{ state_attr('switch.wake_up', 'alarm_id') }}`. Services want that ID, not the entity.
- `binary_sensor.wake_core_ringing` lists the ringing alarms in its `alarm_ids` attribute. Check it before a slow step to make sure nobody dismissed the alarm in the meantime.
- `sensor.wake_core_next_alarm` holds the time of the next alarm, with skips taken into account. A time trigger with an offset on it runs anything a few minutes before the alarm.

## An escalating wake-up

This is the flow from [How I use it](README.md#how-i-use-it). The alarm has a ring duration of 3 minutes and no pause, so a new ring, and a new step, comes every 3 minutes.

| Ring | Lights | Volume | Extra |
|---|---|---|---|
| 1 | 1%, warm | 10% | blinds up |
| 2 | 30%, warm | 30% | |
| 3 | 100%, warm | 60% | |
| 4 | 100%, cold white | 80% | |
| 5 | flashing | 90% | vacuum sent to the bedroom |
| 6 | flashing | 100% | |
| 7+ | flashing | 100% | critical push to the phone |

```yaml
alias: Wake-up escalation
mode: restart
triggers:
  - trigger: event
    event_type: wake_core_ringing
    event_data:
      tag: morning
variables:
  alarm_id: "{{ trigger.event.data.alarm_id }}"
  attempt: "{{ trigger.event.data.attempt }}"
  volume: "{{ [0.1, 0.3, 0.6, 0.8, 0.9, 1.0][[attempt, 6] | min - 1] }}"
actions:
  - if: "{{ attempt == 1 }}"
    then:
      # Remember the volume, so that it can be restored after dismiss.
      - action: scene.create
        data:
          scene_id: before_wake_up
          snapshot_entities:
            - media_player.bedroom_echo
      - action: cover.open_cover
        target:
          entity_id: cover.bedroom_blinds
      - action: media_player.play_media
        target:
          entity_id: media_player.bedroom_echo
        data:
          media_content_id: Metal wake-up
          media_content_type: playlist

  - action: browser_mod.popup
    data:
      browser_id: bedroom_tablet
      title: "{{ trigger.event.data.name }}"
      content: "Ring {{ attempt }}. Get up."
      dismissable: false
      right_button: "I'm up!"
      right_button_action:
        action: wake_core.dismiss
        data:
          alarm_id: "{{ alarm_id }}"
          source: tablet
      left_button: Snooze
      left_button_action:
        action: wake_core.snooze
        data:
          alarm_id: "{{ alarm_id }}"
          source: tablet

  - action: media_player.volume_set
    target:
      entity_id: media_player.bedroom_echo
    data:
      volume_level: "{{ volume }}"

  - choose:
      - conditions: "{{ attempt == 1 }}"
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.bedroom
            data:
              brightness_pct: 1
              color_temp_kelvin: 2700
      - conditions: "{{ attempt == 2 }}"
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.bedroom
            data:
              brightness_pct: 30
              color_temp_kelvin: 2700
      - conditions: "{{ attempt == 3 }}"
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.bedroom
            data:
              brightness_pct: 100
              color_temp_kelvin: 2700
      - conditions: "{{ attempt == 4 }}"
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.bedroom
            data:
              brightness_pct: 100
              color_temp_kelvin: 6500
    default:
      - action: light.turn_on
        target:
          entity_id: light.bedroom
        data:
          brightness_pct: 100
          flash: long

  - if: "{{ attempt == 5 }}"
    then:
      # Plain start here. Most vacuums have their own service to clean one room.
      - action: vacuum.start
        target:
          entity_id: vacuum.robot

  - if: "{{ attempt >= 7 }}"
    then:
      - action: notify.mobile_app_iphone
        data:
          title: Wake up
          message: "Ring {{ attempt }}. The vacuum is already in the bedroom."
          data:
            push:
              sound:
                name: default
                critical: 1
                volume: 1.0

  - action: ai_task.generate_data
    data:
      task_name: Wake-up line
      instructions: >
        You wake me up in the morning. This is ring {{ attempt }}.
        {% if attempt == 1 %}Say a gentle good morning in one sentence.
        {% elif attempt < 5 %}Be firmer and a bit sarcastic, one or two sentences.
        {% else %}No mercy. Roast me for still being in bed, two sentences.{% endif %}
    response_variable: line

  # Generating the line takes a moment. Say it only if the alarm is still ringing.
  - condition: template
    value_template: "{{ alarm_id in state_attr('binary_sensor.wake_core_ringing', 'alarm_ids') }}"
  - action: tts.speak
    target:
      entity_id: tts.home_assistant_cloud
    data:
      media_player_entity_id: media_player.bedroom_echo
      message: "{{ line.data }}"
```

`mode: restart` matters: when the next ring comes while the previous one is still talking, the old run stops and the new step takes over.

I let [GLaSSIST](https://github.com/SmolinskiP/GLaSSIST) say the line instead of `tts.speak`, but any TTS will do.

## A grumpy comment on snooze

`reason: manual` means a person pressed snooze. An unanswered ring that pauses on its own fires `snoozed` too, with `reason: timeout`.

```yaml
alias: Wake-up snoozed
triggers:
  - trigger: event
    event_type: wake_core_snoozed
    event_data:
      tag: morning
      reason: manual
actions:
  - action: browser_mod.close_popup
    data:
      browser_id: bedroom_tablet
  - action: tts.speak
    target:
      entity_id: tts.home_assistant_cloud
    data:
      media_player_entity_id: media_player.bedroom_echo
      message: "Fine. Nine more minutes. I'm counting."
```

## After I'm up

`dismissed` also fires when an alarm is turned off or deleted while it rings. `reason: manual` keeps only a real "I'm up!".

```yaml
alias: Wake-up done
triggers:
  - trigger: event
    event_type: wake_core_dismissed
    event_data:
      tag: morning
      reason: manual
actions:
  - action: browser_mod.close_popup
    data:
      browser_id: bedroom_tablet
  - action: vacuum.return_to_base
    target:
      entity_id: vacuum.robot
  - action: media_player.media_stop
    target:
      entity_id: media_player.bedroom_echo
  - action: scene.turn_on
    target:
      entity_id: scene.before_wake_up
  - action: light.turn_on
    target:
      entity_id: light.bedroom
    data:
      brightness_pct: 100
      color_temp_kelvin: 4000
  - action: weather.get_forecasts
    target:
      entity_id: weather.home
    data:
      type: daily
    response_variable: forecast
  - action: ai_task.generate_data
    data:
      task_name: Good morning
      instructions: >
        Say good morning and summarize today's weather in two sentences:
        {{ forecast['weather.home'].forecast[0] }}
    response_variable: line
  - action: tts.speak
    target:
      entity_id: tts.home_assistant_cloud
    data:
      media_player_entity_id: media_player.bedroom_echo
      message: "{{ line.data }}"
```

## Nobody got up

`missed` comes after the last ring (`reason: max_attempts`) or when the alarm time passed while Home Assistant was down (`reason: overdue`).

```yaml
alias: Wake-up missed
triggers:
  - trigger: event
    event_type: wake_core_missed
actions:
  - action: notify.mobile_app_iphone
    data:
      title: Alarm missed
      message: >
        {{ trigger.event.data.name }}:
        {% if trigger.event.data.reason == 'overdue' %}Home Assistant was down at alarm time.
        {% else %}nobody reacted to {{ trigger.event.data.attempt }} rings.{% endif %}
```

## Coffee before the alarm

Ten minutes before a `morning` alarm the coffee machine starts. The evening before, I fill it with coffee and water and turn on `input_boolean.coffee_loaded`. If I forgot, the speaker tells me so instead.

The trigger fires 10 minutes before the next alarm of any tag, so the condition checks that this one is a `morning` alarm. A skipped alarm makes no coffee, because the sensor already shows the next real ring.

```yaml
alias: Coffee before the alarm
triggers:
  - trigger: time
    at:
      entity_id: sensor.wake_core_next_alarm
      offset: "-00:10:00"
conditions:
  - condition: state
    entity_id: sensor.wake_core_next_alarm
    attribute: tag
    state: morning
actions:
  - if:
      - condition: state
        entity_id: input_boolean.coffee_loaded
        state: "on"
    then:
      - action: switch.turn_on
        target:
          entity_id: switch.coffee_machine
      - action: input_boolean.turn_off
        target:
          entity_id: input_boolean.coffee_loaded
      - delay:
          minutes: 8
      - action: switch.turn_off
        target:
          entity_id: switch.coffee_machine
      - action: tts.speak
        target:
          entity_id: tts.home_assistant_cloud
        data:
          media_player_entity_id: media_player.bedroom_echo
          message: Coffee is ready.
    else:
      - action: tts.speak
        target:
          entity_id: tts.home_assistant_cloud
        data:
          media_player_entity_id: media_player.bedroom_echo
          message: >
            No coffee today. The machine is empty, because somebody did not
            load it last night.
```

## Sunrise before the alarm

The same trick as the coffee: the lights fade in during the 15 minutes before the alarm.

```yaml
alias: Sunrise before the alarm
triggers:
  - trigger: time
    at:
      entity_id: sensor.wake_core_next_alarm
      offset: "-00:15:00"
conditions:
  - condition: state
    entity_id: sensor.wake_core_next_alarm
    attribute: tag
    state: morning
actions:
  - action: light.turn_on
    target:
      entity_id: light.bedroom
    data:
      brightness_pct: 1
      color_temp_kelvin: 2200
  - action: light.turn_on
    target:
      entity_id: light.bedroom
    data:
      brightness_pct: 60
      color_temp_kelvin: 3000
      transition: 900
```

## Skip the alarm on days off

Every evening, if tomorrow is not a workday, skip the next ring of the work alarm. It needs a [Workday](https://www.home-assistant.io/integrations/workday/) sensor with **Days offset** set to 1, so it says whether *tomorrow* is a workday.

```yaml
alias: No alarm on days off
triggers:
  - trigger: time
    at: "20:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.workday_tomorrow
    state: "off"
actions:
  - action: wake_core.skip_next
    data:
      alarm_id: "{{ state_attr('switch.wake_up', 'alarm_id') }}"
      skip: true
```

Skipping is a one-shot, so the alarm is back the day after. Skipping twice changes nothing.

## A bedside button

One press snoozes, a double press dismisses. Without `alarm_id` the services act on every ringing alarm, so the button doesn't need to know which one rings. The event entity and its event types depend on your button.

```yaml
alias: Bedside button
triggers:
  - trigger: state
    entity_id: event.bedside_button_action
conditions:
  - condition: state
    entity_id: binary_sensor.wake_core_ringing
    state: "on"
actions:
  - choose:
      - conditions: "{{ trigger.to_state.attributes.event_type == 'single' }}"
        sequence:
          - action: wake_core.snooze
            data:
              source: button
      - conditions: "{{ trigger.to_state.attributes.event_type == 'double' }}"
        sequence:
          - action: wake_core.dismiss
            data:
              source: button
```

## Setting alarms by voice

Expose these scripts to Assist and say "set an alarm for 6:30" or "skip tomorrow's alarm". An LLM-based assistant fills in the fields from the description.

```yaml
script:
  set_alarm:
    alias: Set an alarm
    description: Sets a one-time alarm for the given time.
    fields:
      time:
        description: Alarm time, for example 06:30
        required: true
        selector:
          time:
    sequence:
      - action: wake_core.create
        data:
          name: Voice alarm
          time: "{{ time }}"
          tag: morning

  skip_tomorrow:
    alias: Skip tomorrow's alarm
    description: Skips the next ring of the work alarm.
    sequence:
      - action: wake_core.skip_next
        data:
          alarm_id: "{{ state_attr('switch.wake_up', 'alarm_id') }}"
          skip: true
```

A one-time alarm turns itself off after it rang. Delete old voice alarms with `wake_core.delete`, or keep reusing one with `wake_core.update`.

## Alarms off while you're away

Nobody home for the night, no alarms. The switches are plain switches, so they work in any automation.

```yaml
alias: Alarms off while away
triggers:
  - trigger: state
    entity_id: zone.home
    to: "0"
    for: "02:00:00"
actions:
  - action: switch.turn_off
    target:
      entity_id:
        - switch.wake_up
        - switch.wake_up_weekend
```
