
# HomeAssistant Desktop Notifications

DesktopAssist is a small python utility that subscribes to events in your local [HomeAssistant](https://en.wikipedia.org/wiki/Home_Assistant), and listens for state or event changes. 

It displays these changes as desktop notifications (via dbus `org.freedesktop.Notifications`), and can also trigger local scripts when configured event conditions are met.

## Background

- If someone rings my doorbell I'd rather automatically play a native RTSP stream on my desktop to see who it is, than to load up the app on my phone or login to the doorbell web interface.
- When a light goes on upstairs due to some automation triggering, I want a message on my desktop that tells me about it, and gently suggests that I start packing up for the night.

That's it from my side, but it's configurable enough to display and run local scripts on any event.

### Methods

Opens up a websocket to your HomeAssistant, and just listens to devices you subscribe to. If an event triggers, it returns the state, along with all (or a configured selection) of attributes. 

The device, state, and attribute values can be passed along as arguments to external shell scripts (or internal python lambdas) meaning your desktop can react to these events as and when they happen.

## Usage

### Setup

Use `pip` or `uv` or Conda/Mamba

```bash
    pip3 install asyncio dbus json yaml websockets
```

### Run

```bash 
    python3 deskassist.py config.yaml
```

### Configuration

A yaml file with 3 sections. Most are self explanatory in the YAML, others will be explained here.

1. `homeassistant`
   - `websocket_api` : Use `ws` if not SSL
   - `token` : A file path containing a token, or a string with the actual Long-lived token. You can get the token at http://<url>/profile/security
   
2. `notification`
   - `replace_id` : Devices that share the same `alias` will replace each other's notifications if this is True. If False, then each event gets a new notification.
   - `icon` 
      - `generate` and `generate_size` : Generates a HomeAssistant-looking SVG icon at the `path` and uses that as the notification icon.

3. `devices`: Multiple entries of the following:
  - `entity_id` : (**Required**) The entity on HomeAssistant. You can search for these names by going to the HomeAssistant Web interface and pressing `e` to search for entities.
  - `alias` : A name for entity to use when displaying notifications for that entity. Defaults to `entity_id`,
  - `on_state_trigger` : Runs a state-specific trigger when the entity's state changes, supplied with 2 arguments: `entity_id` and `state`. If not given, just displays a notification on state change.
    - `python` : A string depicting a lambda function with the above 2 arguments as variables. Technically anything here will be chucked into `eval`, so danger danger danger.
    - `shell` : A path to a shell script with the above 2 arguments as variables.
  - `attributes` : List of attributes to display. If not given, it displays all attributes on state change.
    - `name` : Actual name of the attribute
    - `alias` : Display name for the attribute, defaults to `name`.
    - `on_value_trigger` : Runs a attribute-specific trigger when the entity's state and attributes value changes, supplied with 3 arguments: `entity_id`, `state`, `value`.
      - `python` : A string depicting a lambda function with the above 3 arguments as variables. (Danger danger danger.)
      - `shell` : A path to a shell script with the above 3 arguments as variables.
      

