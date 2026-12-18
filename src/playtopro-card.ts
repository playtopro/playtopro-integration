// src/playtopro-card.ts
//
// Release process
//
// Releases are built by .github/workflows/release.yaml when a tag is pushed:
//
// 1. Merge the changes to main and push.
//
// 2. Create and push a tag named after the release date, vYYYY.M.D with no
//    zero padding (e.g. v2026.9.25). Add a letter for a second release on
//    the same day (e.g. v2026.9.20a):
//      git tag vYYYY.M.D
//      git push origin vYYYY.M.D
//
// 3. The workflow then:
//    - runs "npm ci" and "npm run build" (the minified production build)
//    - writes the tag's version into manifest.json, const.py (JSMODULES) and
//      package.json. The const.py version is the ?v= cache-busting query on
//      the Lovelace resource, so every release makes browsers fetch the new
//      card.
//    - zips custom_components/playtopro and creates the GitHub Release
//
// The built card (frontend/playtopro-card.js and .js.map) is not committed.
// For local testing run "npm run build" (production) or "npm run build:dev" /
// "npm run build:watch" (unminified, inline source map).

import { LitElement, html, css } from "lit";
import { live } from "lit/directives/live.js";
import type { HassEntity } from "home-assistant-js-websocket";
import type { HomeAssistant, LovelaceCardConfig } from "custom-card-helpers";
//import type PlayToProCardEditor from "../editor/playtopro-card-editor"
import "./editor/playtopro-card-editor";

// ---------------- Types ----------------

export interface PlayToProCardConfig extends LovelaceCardConfig {
  device_id: string;
}

export interface GroupConfig {
  name: string;
  icon: string;
  entity_original_name?: string;
  information?: string;
  // Optional percentage setting shown in the group row; clicking it opens a
  // pop-up with a large vertical slider to change it.
  factor?: {
    entity_original_name: string;
    name: string;
  };
  entities: string[];
}

export interface PlayToProConfig {
  zones: string[];
  groups: GroupConfig[];
}

interface ShowNotificationEventDetail {
  message: string;
  duration?: number;
}

// Material Design Icons paths (mdiChartBoxOutline, mdiCog), inlined so the
// card needs no icon package.
const ICON_HISTORY =
  "M9 17H7V10H9V17M13 17H11V7H13V17M17 17H15V13H17V17M19 19H5V5H19V19.1M19 3H5C3.9 3 3 3.9 3 5V19C3 20.1 3.9 21 5 21H19C20.1 21 21 20.1 21 19V5C21 3.9 20.1 3 19 3Z";
const ICON_SETTINGS =
  "M12,15.5A3.5,3.5 0 0,1 8.5,12A3.5,3.5 0 0,1 12,8.5A3.5,3.5 0 0,1 15.5,12A3.5,3.5 0 0,1 12,15.5M19.43,12.97C19.47,12.65 19.5,12.33 19.5,12C19.5,11.67 19.47,11.34 19.43,11L21.54,9.37C21.73,9.22 21.78,8.95 21.66,8.73L19.66,5.27C19.54,5.05 19.27,4.96 19.05,5.05L16.56,6.05C16.04,5.66 15.5,5.32 14.87,5.07L14.5,2.42C14.46,2.18 14.25,2 14,2H10C9.75,2 9.54,2.18 9.5,2.42L9.13,5.07C8.5,5.32 7.96,5.66 7.44,6.05L4.95,5.05C4.73,4.96 4.46,5.05 4.34,5.27L2.34,8.73C2.21,8.95 2.27,9.22 2.46,9.37L4.57,11C4.53,11.34 4.5,11.67 4.5,12C4.5,12.33 4.53,12.65 4.57,12.97L2.46,14.63C2.27,14.78 2.21,15.05 2.34,15.27L4.34,18.73C4.46,18.95 4.73,19.03 4.95,18.95L7.44,17.94C7.96,18.34 8.5,18.68 9.13,18.93L9.5,21.58C9.54,21.82 9.75,22 10,22H14C14.25,22 14.46,21.82 14.5,21.58L14.87,18.93C15.5,18.67 16.04,18.34 16.56,17.94L19.05,18.95C19.27,19.03 19.54,18.95 19.66,18.73L21.66,15.27C21.78,15.05 21.73,14.78 21.54,14.63L19.43,12.97Z";

// ----------- Hard-coded entity mapping (adjust later if desired) ------------

const entityConfig: PlayToProConfig = {
  zones: [
    "Zone 01",
    "Zone 02",
    "Zone 03",
    "Zone 04",
    "Zone 05",
    "Zone 06",
    "Zone 07",
    "Zone 08",
  ],
  groups: [
    {
      name: "Auto Mode",
      icon: "mdi:checkbox-marked-circle-auto-outline",
      entity_original_name: "Auto Mode",
      information:
        "Turn on to use the schedule set in the lichen play app, turn off to schedule using Home Assistant",
      entities: [
        "Zone 01 Auto Mode",
        "Zone 02 Auto Mode",
        "Zone 03 Auto Mode",
        "Zone 04 Auto Mode",
        "Zone 05 Auto Mode",
        "Zone 06 Auto Mode",
        "Zone 07 Auto Mode",
        "Zone 08 Auto Mode",
      ],
    },
    {
      name: "Eco Mode",
      icon: "mdi:leaf",
      entity_original_name: "Eco Mode",
      information:
        "Turn on eco mode to save water during cooler and wet weather. In eco mode, zones water for the percentage shown of their scheduled run time; tap it to change",
      factor: {
        entity_original_name: "Eco Mode Factor",
        name: "Eco run time",
      },
      entities: [
        "Zone 01 Eco Mode",
        "Zone 02 Eco Mode",
        "Zone 03 Eco Mode",
        "Zone 04 Eco Mode",
        "Zone 05 Eco Mode",
        "Zone 06 Eco Mode",
        "Zone 07 Eco Mode",
        "Zone 08 Eco Mode",
      ],
    },
    //{
    //  name: "Sleep Mode",
    //  icon: "mdi:sleep",
    //  entities: [
    //    "Zone 01 Sleep Mode",
    //    "Zone 02 Sleep Mode",
    //    "Zone 03 Sleep Mode",
    //    "Zone 04 Sleep Mode",
    //    "Zone 05 Sleep Mode",
    //    "Zone 06 Sleep Mode",
    //    "Zone 07 Sleep Mode",
    //    "Zone 08 Sleep Mode",
    //  ],
    //},
    {
      name: "Manual Mode",
      icon: "mdi:run",
      information:
        "Manual run allows you to directly control each zone, use these in your HA automation",
      entities: [
        "Zone 01 Manual Mode",
        "Zone 02 Manual Mode",
        "Zone 03 Manual Mode",
        "Zone 04 Manual Mode",
        "Zone 05 Manual Mode",
        "Zone 06 Manual Mode",
        "Zone 07 Manual Mode",
        "Zone 08 Manual Mode",
      ],
    },
  ],
};

// ---------------- Card (React-style class) ----------------

export class PlaytoproCard extends LitElement {
  // --- Styles ---
  static styles = css`
    ha-card {
      padding: 16px;
    }
    .entity {
      margin: 8px 0;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    ha-icon {
      color: var(--primary-color);
      margin-left: 8px;
      vertical-align: middle;
    }
    @keyframes pulse {
      0% {
        opacity: 1;
      }
      30% {
        opacity: 0.4;
      }
      50% {
        opacity: 1;
      }
      100% {
        opacity: 1;
      }
    }
    ha-icon.pulsing {
      animation: pulse 2.5s infinite;
    }
    ha-icon.off {
      color: var(--disabled-text-color);
      opacity: 0.6;
    }
    .factor {
      margin-right: 8px;
      /* Fits within the 24px row height, so every tab is the same height. */
      height: 24px;
      box-sizing: border-box;
      padding: 0 10px;
      line-height: 22px;
      border: 1px solid var(--divider-color);
      border-radius: 16px;
      background: none;
      color: var(--primary-text-color);
      font: inherit;
      font-variant-numeric: tabular-nums;
      cursor: pointer;
    }
    .factor:hover {
      background: var(--secondary-background-color);
    }
    .factor:disabled {
      color: var(--disabled-text-color);
      cursor: default;
    }
    ha-control-select ha-icon {
      vertical-align: middle;
      color: var(--primary-color);
    }
    /* Pop-up laid out like Home Assistant's light brightness dialog. */
    .dialog-title {
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      overflow: hidden;
    }
    .dialog-title .breadcrumb {
      padding: 0;
      border: none;
      background: none;
      color: var(--secondary-text-color);
      font: inherit;
      font-size: 14px;
      line-height: 16px;
      cursor: pointer;
    }
    .dialog-title .breadcrumb:hover {
      text-decoration: underline;
    }
    .dialog-title .main {
      margin: 0;
      color: var(--primary-text-color);
      font-size: 22px;
      line-height: 28px;
      font-weight: 500;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .factor-dialog {
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 8px 0 24px;
    }
    .factor-dialog ha-big-number {
      font-size: 57px;
      line-height: 1.1;
    }
    .factor-dialog .when {
      margin-bottom: 24px;
      color: var(--secondary-text-color);
      font-weight: 500;
    }
    .factor-dialog ha-control-slider {
      height: 45vh;
      max-height: 320px;
      min-height: 200px;
      --control-slider-thickness: 130px;
      --control-slider-border-radius: 36px;
      /* Same blue as the rest of the card. */
      --control-slider-color: var(--primary-color);
      --control-slider-background: var(--primary-color);
      --control-slider-background-opacity: 0.2;
    }
  `;

  // --- HA-managed "props" ---
  private _hass?: HomeAssistant; // backing field for getter/setter
  private _config?: PlayToProCardConfig; // set via setConfig()

  // --- Your internal "state" ---
  private _selectedGroup: number;
  private _deviceId?: string;
  private _deviceEntities: Array<{ entity_id: string; [k: string]: unknown }>;
  // Device whose entities are in _deviceEntities (set even when it has none).
  private _loadedDeviceId?: string;
  // Registry fetch in flight, so hass updates don't start another one.
  private _loading?: Promise<void>;
  // hass.entities object the list was loaded against. The frontend replaces
  // it whenever the entity registry changes, so a new object means reload.
  private _loadedRegistry?: unknown;
  // Factor pop-up: the number entity it is open for, and the value shown
  // while the slider is being dragged.
  private _factorDialog?: { entityId: string; name: string };
  private _factorDragValue?: number;

  constructor() {
    super();
    // Initialize state (React constructor style)
    this._selectedGroup = entityConfig.groups.length - 1;
    this._deviceEntities = [];
  }

  // React: componentDidMount
  connectedCallback() {
    super.connectedCallback();
    // Nothing special needed here yet (bootstrap happens in setConfig)
  }

  // React: componentWillUnmount
  disconnectedCallback() {
    super.disconnectedCallback();
    // Clean up timers/subscriptions if you add any later.
  }

  // Expose hass as a property HA writes to repeatedly (React-like "new props")
  public get hass() {
    return this._hass as HomeAssistant;
  }

  public set hass(next: HomeAssistant) {
    if (this._hass !== next) {
      this._hass = next;
      this._ensureEntities();
      this.requestUpdate();
    }
  }

  // Lovelace calls this with the card configuration, and again each time the
  // editor changes it (React: "receive new props").
  public setConfig(config: PlayToProCardConfig): void {
    this._config = config;
    if (config.device_id !== this._deviceId) {
      // Drop the previous device's entities so they are never shown for the
      // newly selected device.
      this._deviceId = config.device_id;
      this._deviceEntities = [];
      this._loadedDeviceId = undefined;
    }
    this._ensureEntities();
    this.requestUpdate();
  }

  // Load the device's entities once, and again only when the selected device
  // or the entity registry changes. hass is updated on every state change,
  // so this must stay cheap when nothing needs loading.
  private _ensureEntities(): void {
    if (!this._hass || !this._deviceId || this._loading) return;
    const registry = (this._hass as any).entities;
    if (
      this._loadedDeviceId === this._deviceId &&
      (registry === undefined || registry === this._loadedRegistry)
    ) {
      return;
    }
    this._loading = this._loadEntities(this._deviceId, registry).finally(() => {
      this._loading = undefined;
      // The device may have changed while we were loading.
      this._ensureEntities();
    });
  }

  private async _loadEntities(deviceId: string, registry: unknown) {
    try {
      // The full registry list includes original_name, which stays stable
      // even if the user renames entities.
      const entities = await this._hass!.callWS<any[]>({
        type: "config/entity_registry/list",
      });
      if (deviceId !== this._deviceId) return; // stale result
      this._deviceEntities = entities.filter(
        (e) => e.device_id === deviceId && e.platform === "playtopro"
      );
      this._loadedDeviceId = deviceId;
      this._loadedRegistry = registry;
    } catch (err) {
      console.error("playtopro-card: unable to load entities", err);
      // Mark as loaded so we don't retry on every state change; a registry
      // change or a new device selection triggers another attempt.
      this._loadedDeviceId = deviceId;
      this._loadedRegistry = registry;
    } finally {
      this.requestUpdate();
    }
  }

  // React: shouldComponentUpdate
  protected shouldUpdate(_changed: Map<string, unknown>) {
    // Return false to skip renders if you need performance optimisations.
    return true;
  }

  // React: componentDidUpdate(prevProps, prevState)
  protected updated(_changed: Map<string, unknown>) {
    // Post-render effects if needed.
  }

  // --- UI event handlers ---

  private _groupChanged = (e: CustomEvent) => {
    const n = Number(e.detail.value);
    if (!Number.isNaN(n) && n !== this._selectedGroup) {
      this._selectedGroup = n;
      this.requestUpdate();
    }
  };

  private _entityClicked = (e: Event) => {
    const el = e.currentTarget as HTMLElement;
    const entityId = el.dataset.entityId;
    if (!entityId) return;

    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        detail: { entityId },
        bubbles: true,
        composed: true,
      })
    );
  };

  private _informationClicked = (e: Event) => {
    const el = e.currentTarget as HTMLElement;
    const information = el.dataset.information?.trim();
    if (!information) return;

    const evt = new CustomEvent<ShowNotificationEventDetail>(
      "hass-notification",
      {
        detail: { message: information, duration: 8000 },
        bubbles: true,
        composed: true,
      }
    );
    this.dispatchEvent(evt);
  };

  private _getIconForState(value: string): string {
    switch ((value ?? "").toLowerCase()) {
      case "on":
        return "mdi:sprinkler-variant";
      case "off":
        return "mdi:sprout";
      default:
        return "mdi:help-circle";
    }
  }

  private async _toggleEntity(e: Event) {
    const input = e.currentTarget as HTMLInputElement;
    const entityId = input.dataset.entityId;
    if (!entityId || !this._hass) return;

    try {
      await this._hass.callService(
        "switch",
        input.checked ? "turn_on" : "turn_off",
        {
          entity_id: entityId,
        }
      );
    } catch (err) {
      // Home Assistant already shows the error to the user; log it here and
      // let the re-render below put the switch back to the real state.
      console.error(`playtopro-card: unable to toggle ${entityId}`, err);
    } finally {
      // Switches are bound with live(), so this resets them to the entity's
      // state if the call failed or the device didn't change.
      this.requestUpdate();
    }
  }

  // The group's percentage setting (eco mode factor), shown as a button in
  // the group row. Clicking it opens Home Assistant's more-info dialog for
  // the number entity, like a light's brightness.
  private _renderFactor(groupCfg: GroupConfig) {
    const factor = groupCfg.factor;
    if (!factor) return html``;

    const entity = this._deviceEntities.find(
      (e) => e.original_name === factor.entity_original_name
    );
    const state: HassEntity | undefined = entity
      ? this._hass!.states[entity.entity_id]
      : undefined;
    if (!entity || !state) return html``;

    const value = Number(state.state);
    const available = state.state !== "unavailable" && !Number.isNaN(value);
    const unit = state.attributes.unit_of_measurement ?? "%";

    return html`
      <button
        class="factor"
        title=${factor.name}
        aria-label="${factor.name}: ${available ? `${value} ${unit}` : "unavailable"}"
        .disabled=${!available}
        @click=${() => this._openFactorDialog(entity.entity_id, factor.name)}
      >
        ${available ? `${value} ${unit}` : "–"}
      </button>
    `;
  }

  private _openFactorDialog(entityId: string, name: string) {
    this._factorDialog = { entityId, name };
    this._factorDragValue = undefined;
    this.requestUpdate();
  }

  private _closeFactorDialog = () => {
    this._factorDialog = undefined;
    this._factorDragValue = undefined;
    this.requestUpdate();
  };

  private _factorSliderMoved = (e: CustomEvent) => {
    const v = Number(e.detail?.value);
    this._factorDragValue = Number.isNaN(v) ? undefined : v;
    this.requestUpdate();
  };

  private _factorSliderChanged = async (e: CustomEvent) => {
    const entityId = this._factorDialog?.entityId;
    const value = Number(e.detail?.value);
    this._factorDragValue = undefined;
    if (!entityId || !this._hass || Number.isNaN(value)) return;
    try {
      await this._hass.callService("number", "set_value", {
        entity_id: entityId,
        value,
      });
    } catch (err) {
      console.error(`playtopro-card: unable to set ${entityId}`, err);
    } finally {
      // The slider is bound with live(), so this puts it back to the
      // entity's value if the call failed.
      this.requestUpdate();
    }
  };

  // Breadcrumb: go to the device's page, as the more-info dialog does.
  private _openDevicePage = () => {
    if (!this._deviceId) return;
    this._closeFactorDialog();
    history.pushState(null, "", `/config/devices/device/${this._deviceId}`);
    window.dispatchEvent(new CustomEvent("location-changed"));
  };

  // Hand over to Home Assistant's own more-info dialog on the given view.
  private _openMoreInfo(view: "history" | "settings") {
    const entityId = this._factorDialog?.entityId;
    if (!entityId) return;
    this._closeFactorDialog();
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        detail: { entityId, view },
        bubbles: true,
        composed: true,
      })
    );
  }

  private _renderFactorDialog() {
    const dialog = this._factorDialog;
    if (!dialog || !this._hass) return html``;
    const state: HassEntity | undefined = this._hass.states[dialog.entityId];
    const value = Number(state?.state);
    const available =
      !!state && state.state !== "unavailable" && !Number.isNaN(value);
    const unit = state?.attributes.unit_of_measurement ?? "%";
    const deviceName =
      (this._hass as any).devices?.[this._deviceId ?? ""]?.name_by_user ??
      (this._hass as any).devices?.[this._deviceId ?? ""]?.name ??
      "";

    return html`
      <ha-dialog
        open
        .accessibleLabel=${dialog.name}
        @closed=${this._closeFactorDialog}
      >
        <!-- Same header layout as Home Assistant's more-info dialog: the
             device name as a breadcrumb above the setting's name. -->
        <span slot="headerTitle" class="dialog-title">
          ${deviceName
            ? html`<button class="breadcrumb" @click=${this._openDevicePage}>
                ${deviceName}
              </button>`
            : html``}
          <p class="main">${dialog.name}</p>
        </span>
        <ha-icon-button
          slot="headerActionItems"
          .path=${ICON_HISTORY}
          label="History"
          @click=${() => this._openMoreInfo("history")}
        ></ha-icon-button>
        <ha-icon-button
          slot="headerActionItems"
          .path=${ICON_SETTINGS}
          label="Settings"
          @click=${() => this._openMoreInfo("settings")}
        ></ha-icon-button>
        <div class="factor-dialog">
          ${available
            ? html`<ha-big-number
                .value=${this._factorDragValue ?? value}
                .unit=${unit}
                .hass=${this._hass}
              ></ha-big-number>`
            : html`<ha-big-number .value=${"–"}></ha-big-number>`}
          <div class="when">
            ${state
              ? html`<ha-relative-time
                  .hass=${this._hass}
                  .datetime=${state.last_changed}
                  capitalize
                ></ha-relative-time>`
              : html``}
          </div>
          <ha-control-slider
            vertical
            .value=${live(available ? value : 0)}
            .min=${state?.attributes.min ?? 0}
            .max=${state?.attributes.max ?? 100}
            .step=${state?.attributes.step ?? 1}
            .unit=${unit}
            .locale=${(this._hass as any).locale}
            .disabled=${!available}
            label=${dialog.name}
            @slider-moved=${this._factorSliderMoved}
            @value-changed=${this._factorSliderChanged}
          ></ha-control-slider>
        </div>
      </ha-dialog>
    `;
  }

  // --- render (React: render()) ---

  protected render() {
    if (!this._hass) {
      return html`<ha-card><div>Waiting for Home Assistant...</div></ha-card>`;
    }
    else if (!this._config) {
      return html`<ha-card><div>No configuration...</div></ha-card>`;
    }
    else if (this._config.device_id === undefined) {
      return html`<ha-card
        ><div>No device configured, check yaml...</div></ha-card
      >`;
    }
    else if (this._config.device_id === "") {
      return html`<ha-card><div>No device selected...</div></ha-card>`;
    }
    else if (this._loadedDeviceId !== this._config.device_id) {
      return html`<ha-card><div>Loading entities...</div></ha-card>`;
    }
    else if (this._deviceEntities.length === 0) {
      return html`<ha-card
        ><div>No playtopro entities found for this device.</div></ha-card
      >`;
    }

    let groupCfg: GroupConfig = entityConfig.groups[this._selectedGroup];
    let groupEntity = groupCfg.entity_original_name ? this._deviceEntities.find(
      (e) => e.original_name === groupCfg.entity_original_name
    ) : undefined;
    let groupEntityState: HassEntity | undefined = groupEntity
      ? this._hass.states[groupEntity.entity_id]
      : undefined;

    return html`
      <ha-card>
        <ha-control-select
          fixedMenuPosition
          naturalMenuWidth
          .value=${String(this._selectedGroup)}
          @value-changed=${this._groupChanged}
          .options=${entityConfig.groups.map((g, i) => ({
            value: String(i),
            icon: html`<ha-icon icon=${g.icon}></ha-icon>`,
          }))}
        >
        </ha-control-select>

        <div class="content">
          <div class="entity">
            <span>${groupCfg.name}</span>
            <div style="display:flex;align-items:center;">
              ${this._renderFactor(groupCfg)}
              ${groupEntityState
                ? html`
                    <ha-switch
                      .checked=${live(groupEntityState?.state === "on")}
                      data-entity-id=${groupEntity?.entity_id ?? ""}
                      @change=${this._toggleEntity}
                    ></ha-switch>`
                : html``
              }
              ${groupCfg.information
                ? html `
                    <ha-icon
                      role="img"
                      aria-label="Information"
                      style="cursor:pointer"
                      icon="mdi:information"
                      data-information=${groupCfg.information ?? ""}
                      @click=${this._informationClicked}
                    ></ha-icon>`
                : html``
              }
            </div>
          </div>

          ${entityConfig.zones.map((zone_original_name, index) => {
            // Only show zone rows for entities that belong to this device
            const zoneEntity = this._deviceEntities.find(
              (e) => e.original_name === zone_original_name
            );
            if (!zoneEntity) return html``;

            const zoneState: HassEntity | undefined =
              this._hass!.states[zoneEntity.entity_id];
            const groupZoneEntityOriginalName = groupCfg.entities[index];
            const groupZoneEntity = this._deviceEntities.find(
              (e) => e.original_name === groupZoneEntityOriginalName
            );

            if (!groupZoneEntity) return html``;

            const groupZoneEnitityState: HassEntity | undefined = groupZoneEntity
              ? this._hass!.states[groupZoneEntity.entity_id]
              : undefined;

            if (!zoneState || !groupZoneEnitityState) return html``;

            return html`
              <div class="entity">
                <span
                  style="cursor:pointer"
                  @click=${this._entityClicked}
                  data-entity-id=${zoneEntity.entity_id}
                >
                  ${zoneState.attributes.friendly_name ?? zone_original_name}
                </span>
                <div style="display:flex;align-items:center;">
                  <ha-switch
                    .checked=${live(groupZoneEnitityState.state === "on")}
                    .disabled=${groupEntityState?.state === "off"}
                    data-entity-id=${groupZoneEntity.entity_id}
                    @change=${this._toggleEntity}
                  ></ha-switch>
                  <ha-icon
                    role="img"
                    aria-label="${zoneState.attributes.friendly_name ??
                    zone_original_name} is ${zoneState.state}"
                    icon=${this._getIconForState(zoneState.state)}
                  ></ha-icon>
                </div>
              </div>
            `;
          })}
        </div>
      </ha-card>
      ${this._renderFactorDialog()}
    `;
  }

  // Lovelace sizing hint
  public getCardSize(): number {
    return 2 + entityConfig.zones.length;
  }

  // Lovelace editor factory
  public static getConfigElement(): HTMLElement {
    return document.createElement("playtopro-card-editor");
  }


  // Called by the card picker. Preselect the first playtopro device so the
  // card shows something useful straight away.
  public static getStubConfig(hass?: HomeAssistant): { device_id: string } {
    // IMPORTANT: no "type" here
    return { device_id: firstPlaytoproDevice(hass) ?? "" };
  }

}

// ---------------- Card picker integration ----------------

type DisplayEntity = { platform?: string; device_id?: string };

function playtoproEntities(hass?: HomeAssistant): DisplayEntity[] {
  const entities = (hass as any)?.entities as
    | Record<string, DisplayEntity>
    | undefined;
  return entities
    ? Object.values(entities).filter((e) => e.platform === "playtopro")
    : [];
}

function firstPlaytoproDevice(hass?: HomeAssistant): string | undefined {
  return playtoproEntities(hass).find((e) => e.device_id)?.device_id;
}

// When the user picks an entity in the "Add card" dialog, Home Assistant asks
// each custom card for suggestions. Offer this card, set up for that entity's
// device, whenever a playtopro entity is picked.
function getEntitySuggestion(hass: HomeAssistant, entityId: string) {
  const entity = ((hass as any)?.entities as Record<string, DisplayEntity>)?.[
    entityId
  ];
  if (entity?.platform !== "playtopro" || !entity.device_id) return null;
  return {
    config: { type: "custom:playtopro-card", device_id: entity.device_id },
  };
}

// Register the element
customElements.define("playtopro-card", PlaytoproCard);

// Optional: register metadata for the card picker
declare global {
  interface HTMLElementTagNameMap {
    "playtopro-card": PlaytoproCard;
  }
  interface Window {
    customCards?: Array<{
      type: string;
      name: string;
      description: string;
      documentationURL?: string;
      getEntitySuggestion?: typeof getEntitySuggestion;
    }>;
  }
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "playtopro-card",
  name: "playtopro card",
  description: "Organize and control lichen play devices.",
  documentationURL: "https://github.com/playtopro/playtopro-integration",
  getEntitySuggestion,
});
