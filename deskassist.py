#!/usr/bin/env python3
import logging

from asyncio import run
from dbus import SessionBus, Interface
from json import loads, dumps
from os.path import expanduser, exists, basename
from subprocess import Popen
from sys import argv
from websockets import connect
from yaml import safe_load

class Notify:
    _map = {} ## Title --> NotificationID
    _interface = None
    _iconpath = None
    _iconpathfallback = expanduser('~/.cache/homeassistant.svg')
    _appname = None
    _replaceid = None
    _formatter = None
    log = None

    @staticmethod
    def init(notify_params):
        Notify._appname = notify_params.get("app_name", "HomeAssistant")
        Notify.log = Notify._make_logger(notify_params.get("logging", False))
        Notify.log.debug("Starting logger")
        ##
        Notify._replaceid = notify_params.get("replace_id", True)
        ##
        Notify._iconpath = Notify._set_icon(notify_params.get("icon", False))
        Notify._interface = Interface(SessionBus()
                                      .get_object('org.freedesktop.Notifications',
                                                  '/org/freedesktop/Notifications'),
                                      'org.freedesktop.Notifications')

    @staticmethod
    def send(title, body, expire_timeout=10000):
        '''Send notification with TITLE and BODY, replacing notifications with the same title'''
        replace_id = Notify._map.get(title, 0)
        notid = Notify._interface.Notify(
            Notify._appname, replace_id,  # app_name | replacement_id
            Notify._iconpath, title, body,     # icon | title | body
            [], {}, expire_timeout)    # actions | hints | timeout
        if Notify._replaceid:
            Notify._map[title] = notid

    @staticmethod
    def _make_svg(size, svg_path):
        '''Generate the home assistant icon at SVG_ICON to square pixel SIZE'''
        Notify.log.info("Generating new SVG at '" + svg_path + "'")
        with open(svg_path, 'w') as f:
            f.write(f'<svg width="{size}" height="{size}" viewBox="0 0 240 240" fill="none" xmlns="http://www.w3.org/2000/svg">\
                    <path d="m229 109-99-99c-6-6-15-6-21 0l-99 99c-6 5-10 17-10 25v90c0 9 6 15 15 15h92l-41-40c-2 0-4 1-6 \
                             1-12 0-21-9-21-21 0-11 9-20 21-20 11 0 20 9 20 20 0 3 0 5-1 7l32 32V102c-7-4-12-11-12-19 0-11 \
                             9-20 21-20 11 0 20 9 20 20 0 8-5 15-11 19v81l31-32c-1-1-1-4-1-6 0-11 9-20 21-20 11 0 20 9 20 \
                             20 0 12-9 21-20 21-3 0-5-1-8-2l-43 44v31h96c8 0 15-6 15-15v-90c0-8-5-19-11-25" \
                          fill="#18BCF2"/></svg>')
    @staticmethod
    def _set_icon(icon_params):
        icon_path = Notify._iconpathfallback
        if icon_params:
            icon_path = expanduser(icon_params.get("path", Notify._iconpathfallback))
            if icon_params.get("generate", False):
                Notify._make_svg(icon_params.get("generate_size", 32),
                                 icon_path)

        return(icon_path)

    @staticmethod
    def _make_logger(log_params):
        logger = logging.getLogger(Notify._appname)
        ##
        debug_level = log_params.get("level", "ERROR")
        formatter = log_params.get("format", '%(asctime)s - %(levelname)s - %(message)s')
        ##
        ch = logging.StreamHandler() ## basic console handler is fine
        ch.setFormatter(logging.Formatter(formatter))
        ##
        logger.setLevel(debug_level)
        ch.setLevel(debug_level)
        ##
        logger.addHandler(ch)
        return(logger)


class DesktopAssist:
    _wanted = {}
    _token = None
    _uri = None

    @staticmethod
    def init(config_yaml):
        with open(expanduser(config_yaml), "r") as file:
            config = safe_load(file)

        Notify.init(config["notification"])
        ## Convert device array into dictionary, with entity_id as the key
        DesktopAssist._wanted = {
            v['entity_id']:{
                a:b for a,b in v.items() if a!="entity_id"
            } for x,v in enumerate(config["devices"]) }
        ##
        ha_params = config["homeassistant"]
        DesktopAssist._uri = ha_params["websocket_api"]
        DesktopAssist._token = DesktopAssist._get_token(ha_params["token"])
        run(DesktopAssist.listen())

    @staticmethod
    def _get_token(token):
        try:
            with open(expanduser(token), 'r') as f:
                return(f.read().strip())
        except FileNotFoundError:
            Notify.log.warn("Assuming token is string and not path")
            return(token)

    @staticmethod
    def _find_key_first(data, target):
        """
        Recursively search for the first occurrence of a key in a nested dictionary or list,
        and return its corresponding value immediately.
        """
        if isinstance(data, dict):
            for key, value in data.items():
                if key == target:
                    return value
                elif isinstance(value, (dict, list)):
                    found = DesktopAssist._find_key_first(value, target)
                    if found is not None:
                        return found
        elif isinstance(data, list):
            for item in data:
                found = DesktopAssist._find_key_first(item, target)
                if found is not None:
                    return found
        return None

    @staticmethod
    async def listen():
        async with connect(DesktopAssist._uri) as ws:
            msg = await ws.recv()
            await ws.send(dumps({
                "type": "auth", "access_token": DesktopAssist._token
            }))
            await ws.send(dumps({
                "id": 1 ,"type" : "subscribe_entities",
                "entity_ids" : list(DesktopAssist._wanted.keys())
            }))

            async for message in ws:
                data = loads(message)

                if data['type'] == "event":
                    sub_entities = data["event"].get("a", False)   ## Lists our wanted entities once
                    changed_entities = data["event"].get("c", {})  ## This is the changed wanted entities

                    if sub_entities:
                        result = Notify.send("We're subscribed to",
                                             ("".join(sorted(
                                                 set(["\n- " + DesktopAssist._wanted[x].get(
                                                           "alias", DesktopAssist._wanted[x]["entity_id"]
                                                      )
                                                      for x in sub_entities.keys()]))).strip()))

                    for entity_id, entity_data in changed_entities.items():
                        alias_id = DesktopAssist._wanted[entity_id].get("alias", entity_id)
                        listeners = DesktopAssist._wanted[entity_id].get("attributes", False)
                        msg = ""
                        state = entity_data["+"].get("s", False)
                        attributes = entity_data["+"].get("a", False)
                        if state:
                            msg += "\n- state " + state
                        if listeners:
                            for listen_data in listeners:
                                listen = listen_data['name']
                                listen_alias = listen_data.get("alias", listen)
                                subkey_value = DesktopAssist._find_key_first(attributes, listen)
                                if subkey_value is not None:
                                    msg += "\n- " + listen_alias + " " + str(subkey_value)
                                    ##
                                    script_data = listen_data.get("on_value_trigger", False)
                                    if script_data:
                                        Script.run(script_data, [entity_id, state, subkey_value])

                        else:
                            attrs = entity_data["+"].get("a", {})
                            msg += "".join(["\n- " + x + " " + str(attrs[x]) for x in attrs])
                        ##
                        if len(msg) > 0:
                            result = Notify.send(alias_id, msg.strip())
                        ##
                        script_data = DesktopAssist._wanted[entity_id].get("on_state_trigger", False)
                        if script_data:
                            Script.run(script_data, [entity_id, state])



class Script:
    @staticmethod
    def run(data, args):
        script_sh = data.get("shell", False)
        attr_fn = data.get("python", False)
        if attr_fn:
            Script.python([attr_fn] + args)
        if script_sh:
            Script.shell([script_sh] + args)


    @staticmethod
    def python(cmdargs):
        Notify.log.info("Running Py %s", str(cmdargs))
        fn = eval(cmdargs[0]) ## danger danger danger
        args = cmdargs[1:]
        fn(*args)

    @staticmethod
    def shell(cmdargs):
        scriptname = cmdargs[0]
        if exists(scriptname):
            Notify.log.info("Running Sh %s", str(cmdargs))
            Popen(cmdargs)
        else:
            Notify.log.error("Script path does not exist, unable to execute: %s", str(cmdargs))

if __name__ == "__main__":
    if len(argv) < 2 or (not exists(argv[1])):
        print('''\
HomeAssistant desktop notifier.
Subscribes to devices of choice and their attributes and displays notifications on \
their event status. Can run local triggers on event updates.

  usage: %s <config_file.yaml>
    ''' % basename(argv[0]))
        exit(255)
    config_file = argv[1]
    DesktopAssist.init(config_file)

