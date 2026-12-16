"""Config flow for Steam Palette."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ENTITY_ID,
    CONF_LAMPS,
    CONF_SOURCE_ENTITY,
    CONF_X,
    CONF_Y,
    DEFAULT_SOURCE_ENTITY,
    DOMAIN,
)


class SteamPaletteConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle initial setup."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Create one Steam Palette entry."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            return self.async_create_entry(title="Steam Palette", data={})

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({}),
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> SteamPaletteOptionsFlow:
        """Get options flow."""
        return SteamPaletteOptionsFlow()


class SteamPaletteOptionsFlow(config_entries.OptionsFlow):
    """Manage lamp and source sensor options."""

    def __init__(self) -> None:
        self._selected_entity: str | None = None
        self._selected_game = None

    @property
    def _options(self) -> dict[str, Any]:
        return dict(self.config_entry.options)

    @property
    def _lamps(self) -> list[dict[str, Any]]:
        return [
            dict(lamp)
            for lamp in self.config_entry.options.get(CONF_LAMPS, [])
        ]

    def _save(self, **updates: Any) -> config_entries.ConfigFlowResult:
        """Save changed values while preserving all other options."""
        options = self._options
        options.update(updates)
        return self.async_create_entry(title="", data=options)

    def _lamp_choices(self) -> list[dict[str, str]]:
        choices = []
        for lamp in self._lamps:
            entity_id = lamp[CONF_ENTITY_ID]
            state = self.hass.states.get(entity_id)
            friendly_name = (
                state.attributes.get("friendly_name", entity_id)
                if state else entity_id
            )
            choices.append({
                "value": entity_id,
                "label": f"{friendly_name} ({entity_id})",
            })
        return choices

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Show management menu."""
        # Explicit labels bypass frontend translation lookup for menu entries.
        # Use the Home Assistant server language; English is the fallback.
        labels = {'de': {'add_lamp': 'Lampe hinzufügen',
                'configure_source': 'Steam-Spielesensor auswählen',
                'configure_weight': 'Farbgewichtung einstellen',
                'edit_lamp': 'Position einer Lampe ändern',
                'manage_brightness_profiles': 'Spielprofile verwalten',
                'remove_lamp': 'Lampe entfernen'},
         'en': {'add_lamp': 'Add a light',
                'configure_source': 'Choose Steam game sensor',
                'configure_weight': 'Adjust color weighting',
                'edit_lamp': 'Edit light position',
                'manage_brightness_profiles': 'Manage game profiles',
                'remove_lamp': 'Remove a light'}}
        language = self.hass.config.language.split("-")[0].lower()
        localized = labels.get(language, labels["en"])
        steps = ["configure_source", "configure_weight", "add_lamp", "manage_brightness_profiles"]
        if self._lamps:
            steps.extend(["edit_lamp", "remove_lamp"])
        menu_options = {step: localized[step] for step in steps}
        return self.async_show_menu(
            step_id="init",
            menu_options=menu_options,
        )

    async def async_step_configure_weight(self, user_input=None):
        if user_input is not None:
            return self._save(position_weight=user_input["position_weight"])
        return self.async_show_form(step_id="configure_weight", data_schema=vol.Schema({
            vol.Required("position_weight", default=self._options.get("position_weight", 60)): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=100, step=5, mode=selector.NumberSelectorMode.SLIDER, unit_of_measurement="%"))
        }))

    async def async_step_configure_source(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Choose the Steam game sensor."""
        if user_input is not None:
            return self._save(**{
                CONF_SOURCE_ENTITY: user_input[CONF_SOURCE_ENTITY]
            })

        current = self.config_entry.options.get(
            CONF_SOURCE_ENTITY, DEFAULT_SOURCE_ENTITY
        )
        schema = vol.Schema({
            vol.Required(
                CONF_SOURCE_ENTITY, default=current
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            )
        })
        return self.async_show_form(
            step_id="configure_source",
            data_schema=schema,
        )

    async def async_step_add_lamp(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Add a lamp."""
        if user_input is not None:
            lamps = self._lamps
            entity_id = user_input[CONF_ENTITY_ID]
            if any(lamp[CONF_ENTITY_ID] == entity_id for lamp in lamps):
                return self.async_show_form(
                    step_id="add_lamp",
                    data_schema=self._add_lamp_schema(),
                    errors={"base": "entity_already_added"},
                )
            lamps.append({
                CONF_ENTITY_ID: entity_id,
                CONF_X: user_input[CONF_X],
                CONF_Y: user_input[CONF_Y],
            })
            return self._save(**{CONF_LAMPS: lamps})

        return self.async_show_form(
            step_id="add_lamp",
            data_schema=self._add_lamp_schema(),
        )

    @staticmethod
    def _add_lamp_schema() -> vol.Schema:
        return vol.Schema({
            vol.Required(CONF_ENTITY_ID): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="light")
            ),
            vol.Required(CONF_X, default=50): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0, max=100, step=1,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(CONF_Y, default=50): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0, max=100, step=1,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        })

    async def async_step_edit_lamp(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Select lamp to edit."""
        if user_input is not None:
            self._selected_entity = user_input[CONF_ENTITY_ID]
            return await self.async_step_edit_lamp_values()

        return self.async_show_form(
            step_id="edit_lamp",
            data_schema=vol.Schema({
                vol.Required(CONF_ENTITY_ID): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=self._lamp_choices(),
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            }),
        )

    async def async_step_edit_lamp_values(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Edit selected lamp coordinates."""
        lamps = self._lamps
        current = next(
            (lamp for lamp in lamps
             if lamp[CONF_ENTITY_ID] == self._selected_entity),
            None,
        )
        if current is None:
            return await self.async_step_init()

        if user_input is not None:
            for lamp in lamps:
                if lamp[CONF_ENTITY_ID] == self._selected_entity:
                    lamp[CONF_X] = user_input[CONF_X]
                    lamp[CONF_Y] = user_input[CONF_Y]
                    break
            return self._save(**{CONF_LAMPS: lamps})

        return self.async_show_form(
            step_id="edit_lamp_values",
            data_schema=vol.Schema({
                vol.Required(
                    CONF_X, default=current[CONF_X]
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=100, step=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_Y, default=current[CONF_Y]
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=100, step=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }),
            description_placeholders={"entity_id": self._selected_entity},
        )

    async def async_step_remove_lamp(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Remove selected lamp."""
        if user_input is not None:
            lamps = [
                lamp for lamp in self._lamps
                if lamp[CONF_ENTITY_ID] != user_input[CONF_ENTITY_ID]
            ]
            return self._save(**{CONF_LAMPS: lamps})

        return self.async_show_form(
            step_id="remove_lamp",
            data_schema=vol.Schema({
                vol.Required(CONF_ENTITY_ID): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=self._lamp_choices(),
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            }),
        )

    @property
    def _profile_store(self):
        return self.hass.data[DOMAIN][self.config_entry.entry_id]["profiles"]

    async def async_step_manage_brightness_profiles(self, user_input=None):
        if user_input is not None:
            self._selected_game = user_input["game"]
            return await self.async_step_game_actions()
        choices = [{"value": key, "label": f"{value['name']} ({key})"}
                   for key, value in sorted(self._profile_store.data.items(), key=lambda item: item[1]["name"].casefold())]
        if not choices:
            return self.async_show_form(step_id="profiles_empty", data_schema=vol.Schema({}))
        return self.async_show_form(step_id="manage_brightness_profiles", data_schema=vol.Schema({
            vol.Required("game"): selector.SelectSelector(selector.SelectSelectorConfig(options=choices, mode=selector.SelectSelectorMode.DROPDOWN))}))

    async def async_step_profiles_empty(self, user_input=None):
        return await self.async_step_init()

    async def async_step_profile_values(self, user_input=None):
        profile = self._profile_store.data.get(self._selected_game)
        if profile is None:
            return await self.async_step_manage_brightness_profiles()
        lamps = self._lamp_choices()
        # Dynamic field labels use schema descriptions (not static translation keys).
        if user_input is not None:
            values = {lamp["value"]: 100 if user_input.get("reset_profile") else user_input[lamp["value"]] for lamp in lamps}
            brightness = await self._profile_store.update(self._selected_game, values, self._lamps)
            runtime = self.hass.data[DOMAIN][self.config_entry.entry_id]
            runtime["coordinator"].apply_brightness(self._selected_game, brightness)
            return self.async_abort(reason="profile_saved")
        schema = {vol.Required(lamp["value"], default=profile["brightness"].get(lamp["value"], 100), description={"name": lamp["label"]}): selector.NumberSelector(selector.NumberSelectorConfig(min=0, max=100, step=1, mode=selector.NumberSelectorMode.SLIDER, unit_of_measurement="%")) for lamp in lamps}
        schema[vol.Optional("reset_profile", default=False)] = selector.BooleanSelector()
        return self.async_show_form(step_id="profile_values", data_schema=vol.Schema(schema), description_placeholders={"game": profile["name"], "lamps": "\n".join(f"- {lamp['label']}" for lamp in lamps)})

    async def async_step_game_actions(self, user_input=None):
        de = self.hass.config.language.split("-")[0] == "de"
        return self.async_show_menu(step_id="game_actions", menu_options={
            "profile_values": "Helligkeiten bearbeiten" if de else "Edit brightness",
            "delete_game": "Spielprofil vollständig löschen" if de else "Delete all game data"})

    async def async_step_delete_game(self, user_input=None):
        profile = self._profile_store.data.get(self._selected_game)
        if profile is None:
            return await self.async_step_manage_brightness_profiles()
        if user_input is not None:
            if not user_input.get("confirm"):
                return await self.async_step_game_actions()
            coordinator = self.hass.data[DOMAIN][self.config_entry.entry_id]["coordinator"]
            try:
                if not await coordinator.delete_game(self._selected_game):
                    return self.async_abort(reason="game_active")
            except OSError:
                return self.async_abort(reason="delete_failed")
            return self.async_abort(reason="game_deleted")
        return self.async_show_form(step_id="delete_game", data_schema=vol.Schema({
            vol.Required("confirm", default=False): selector.BooleanSelector()}),
            description_placeholders={"game": profile["name"]})
