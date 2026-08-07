<script setup>
import { computed, h, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import ViewComposer from '@shared/_ViewComposer.vue';
import ConfigurableIcon from '@shared/ConfigurableIcon.vue';
import DockMenuButton from '@shared/DockMenuButton.vue';
import { useDockRegistry } from '@shared-composables/useDockRegistry.js';
import { usePageRegistry } from '@shared-composables/usePageRegistry.js';
import { useOpenClaw } from '@shared-composables/useOpenClaw.js';
import { useDroneTelemetry } from '@shared-composables/useDroneTelemetry.js';
import { useStreamConfig } from '@shared-composables/useStreamConfig.js';
import { createWhepPlayer } from '@shared-composables/useWhepPlayer.js';

const API_BASE = import.meta.env.DEV ? 'http://localhost:8000' : '';
const EMPTY_FLIGHT = { mode: '-', vx: 0, vy: 0, yaw: 0, vz: 0 };
const EMPTY_CAMERA = { mode: '-', yaw: 0, pitch: 0, roll: 0 };

const { t } = useI18n();
const { leftItems, rightItems, registerLeft, clear } = useDockRegistry();
const { pages, registerPage, unregisterPage } = usePageRegistry();
const { status, error, messages, isConnected, sendMessage } = useOpenClaw();
const { telemetry } = useDroneTelemetry();
const { streams } = useStreamConfig();

const input = ref('');
const messagesRef = ref(null);
const gateEnabled = ref(false);
const gateLoading = ref(true);
const gateSaving = ref(false);
const gateError = ref('');
const serviceStatus = ref(null);
const videoEl = ref(null);
const videoPlaying = ref(false);
const videoFailed = ref(false);
const primaryStream = computed(() => streams.value[0] || null);
const postureState = computed(() => serviceStatus.value?.posture?.state || 'unknown');
const postureConfidence = computed(() => serviceStatus.value?.posture?.confidence ?? null);
const fallEvent = computed(() => serviceStatus.value?.recognition?.fall || null);
const fallState = computed(() => fallEvent.value?.state || 'unknown');
const signEvent = computed(() => serviceStatus.value?.recognition?.sign_language || null);
const signState = computed(() => signEvent.value?.state || 'unknown');
const missionState = computed(() => serviceStatus.value?.mission?.state || 'IDLE');
const missionProgress = computed(() => {
  const value = Number(serviceStatus.value?.mission?.progress || 0);
  return Math.max(0, Math.min(100, Math.round(value * 100)));
});

const player = createWhepPlayer({
  url: () => primaryStream.value?.whep_url || '',
  logTag: 'copilot',
});

function formatValue(value, digits = 2, unit = '') {
  if (value === null || value === undefined || value === '') return '--';
  const number = Number(value);
  return Number.isFinite(number) ? `${number.toFixed(digits)}${unit}` : '--';
}

async function handleSend() {
  const text = input.value.trim();
  if (!text || !isConnected.value) return;
  input.value = '';
  await sendMessage(text);
}

function handleKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    handleSend();
  }
}

async function refreshStatus() {
  try {
    const response = await fetch(`${API_BASE}/api/copilot/status`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    serviceStatus.value = data;
    if (!gateSaving.value) gateEnabled.value = Boolean(data.gate?.enabled);
    gateError.value = '';
  } catch (fetchError) {
    gateError.value = fetchError.message;
  } finally {
    gateLoading.value = false;
  }
}

async function updateGate() {
  const requested = !gateEnabled.value;
  gateSaving.value = true;
  gateError.value = '';
  try {
    const response = await fetch(`${API_BASE}/api/copilot/gate`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: requested }),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    gateEnabled.value = Boolean(data.enabled);
  } catch (fetchError) {
    gateError.value = fetchError.message || t('copilotview.gate_error');
  } finally {
    gateSaving.value = false;
  }
}

function attachVideo() {
  if (!videoEl.value || !primaryStream.value?.whep_url) return;
  videoPlaying.value = false;
  videoFailed.value = false;
  player.attach(videoEl.value);
  player.start();
}

function onVideoPlaying() {
  videoPlaying.value = true;
  videoFailed.value = false;
}

function onVideoError() {
  videoFailed.value = true;
}

watch(messages, () => {
  nextTick(() => {
    if (messagesRef.value) messagesRef.value.scrollTop = messagesRef.value.scrollHeight;
  });
}, { deep: true });

watch(() => primaryStream.value?.whep_url, (nextUrl, previousUrl) => {
  if (!nextUrl || nextUrl === previousUrl || !videoEl.value) return;
  player.stop();
  nextTick(attachVideo);
});

let statusTimer = null;

onMounted(() => {
  const pageEntries = [
    ['aerial', 'aerialview.page_aerial', '/'],
    ['map', 'aerialview.page_map', '/map'],
    ['realdrone', 'aerialview.page_realdrone', '/real-drone'],
    ['extensions', 'aerialview.page_extensions', '/extensions'],
    ['chat', 'aerialview.page_chat', '/chat'],
    ['copilot', 'copilotview.page_name', '/copilot'],
    ['myspace', 'aerialview.page_myspace', '/myspace'],
  ];
  pageEntries.forEach(([id, nameKey, route]) => registerPage({ id, nameKey, route }));
  registerLeft({
    id: 'pages',
    render: () => h(DockMenuButton, {
      icon: 'MENU_ROUTER',
      titleKey: 'copilotview.pages',
      pages,
    }),
  });

  refreshStatus();
  statusTimer = setInterval(refreshStatus, 5000);
  nextTick(attachVideo);
});

onUnmounted(() => {
  clearInterval(statusTimer);
  player.stop();
  clear();
  ['aerial', 'map', 'realdrone', 'extensions', 'chat', 'copilot', 'myspace']
    .forEach(unregisterPage);
});
</script>

<template>
  <ViewComposer
    :left-items="leftItems"
    :right-items="rightItems"
    :show-flight="false"
    :show-camera="false"
    :show-hud="false"
    :flight="EMPTY_FLIGHT"
    :camera="EMPTY_CAMERA"
  >
    <template #background>
      <div class="copilot-page">
        <section class="chat-pane" aria-labelledby="copilot-chat-title">
          <header class="pane-header">
            <div>
              <p class="section-label">{{ t('copilotview.conversation') }}</p>
              <h1 id="copilot-chat-title">{{ t('copilotview.title') }}</h1>
            </div>
            <span class="connection-state" :class="`connection-state--${status}`">
              {{ t(`copilotview.status_${status}`) }}
            </span>
          </header>

          <div ref="messagesRef" class="messages" aria-live="polite">
            <div
              v-for="message in messages"
              :key="message.id"
              class="message-row"
              :class="`message-row--${message.sender}`"
            >
              <span v-if="message.sender === 'bot'" class="avatar">
                <ConfigurableIcon name="AGENT_OPENCLAW" :size="30" />
              </span>
              <div class="message-bubble" :class="`message-bubble--${message.sender}`">
                <p>{{ message.text }}</p>
                <time>{{ message.time }}</time>
              </div>
            </div>
            <p v-if="error" class="chat-error">{{ error }}</p>
          </div>

          <footer class="composer">
            <textarea
              v-model="input"
              rows="1"
              :placeholder="t('copilotview.type_message')"
              :disabled="!isConnected"
              @keydown="handleKeydown"
            />
            <button
              type="button"
              class="send-button"
              :title="t('copilotview.send')"
              :disabled="!isConnected || !input.trim()"
              @click="handleSend"
            >
              <ConfigurableIcon name="CHAT_SEND" :size="19" />
            </button>
          </footer>
        </section>

        <aside class="operations-pane">
          <section class="gate-section">
            <div class="section-heading">
              <div>
                <p class="section-label">{{ t('copilotview.flight_permission') }}</p>
                <h2>{{ gateEnabled ? t('copilotview.gate_on') : t('copilotview.gate_off') }}</h2>
              </div>
              <button
                type="button"
                class="gate-switch"
                :class="{ 'gate-switch--on': gateEnabled }"
                role="switch"
                :aria-checked="gateEnabled"
                :disabled="gateLoading || gateSaving"
                @click="updateGate"
              >
                <span />
              </button>
            </div>
            <p class="section-copy">
              {{ gateLoading ? t('copilotview.gate_loading') : (gateEnabled ? t('copilotview.gate_detail_on') : t('copilotview.gate_detail_off')) }}
            </p>
            <p v-if="gateError" class="inline-error">{{ t('copilotview.gate_error') }} {{ gateError }}</p>
          </section>

          <section class="guardian-section">
            <div class="section-heading telemetry-heading">
              <div>
                <p class="section-label">{{ t('copilotview.human_recognition') }}</p>
                <h2>{{ t('copilotview.recognition_overview') }}</h2>
              </div>
              <span
                class="link-dot"
                :class="{ 'link-dot--on': serviceStatus !== null }"
              />
            </div>
            <div class="recognition-grid">
              <article class="recognition-card" :class="{ 'recognition-card--ok': postureState === 'normal' }">
                <div class="recognition-card__heading">
                  <span>{{ t('copilotview.posture_guardian') }}</span>
                  <strong>{{ postureConfidence === null ? '--' : `${Math.round(postureConfidence * 100)}%` }}</strong>
                </div>
                <p>{{ t(`copilotview.posture_${postureState}`) }}</p>
                <small>{{ t('copilotview.duration') }} {{ formatValue(serviceStatus?.posture?.duration_s, 1, ' s') }}</small>
              </article>

              <article
                class="recognition-card"
                :class="{
                  'recognition-card--ok': fallState === 'upright',
                  'recognition-card--alert': fallEvent?.requires_attention,
                }"
              >
                <div class="recognition-card__heading">
                  <span>{{ t('copilotview.fall_detection') }}</span>
                  <strong>{{ fallEvent?.confidence === undefined ? '--' : `${Math.round(fallEvent.confidence * 100)}%` }}</strong>
                </div>
                <p>{{ t(`copilotview.fall_${fallState}`) }}</p>
                <small>{{ t('copilotview.duration') }} {{ formatValue(fallEvent?.duration_s, 1, ' s') }}</small>
              </article>

              <article class="recognition-card" :class="{ 'recognition-card--ok': signState === 'recognized' }">
                <div class="recognition-card__heading">
                  <span>{{ t('copilotview.sign_language') }}</span>
                  <strong>{{ signEvent?.confidence === undefined ? '--' : `${Math.round(signEvent.confidence * 100)}%` }}</strong>
                </div>
                <p>{{ signEvent?.translated_text || t(`copilotview.sign_${signState}`) }}</p>
                <small>{{ signEvent?.gesture || t('copilotview.no_gesture') }}</small>
              </article>
            </div>

            <dl class="link-grid mission-grid">
              <div>
                <dt>{{ t('copilotview.mission') }}</dt>
                <dd>{{ missionState }}</dd>
              </div>
              <div>
                <dt>{{ t('copilotview.waypoint') }}</dt>
                <dd>{{ serviceStatus?.mission?.current_waypoint || 0 }}/{{ serviceStatus?.mission?.total_waypoints || 0 }}</dd>
              </div>
            </dl>
            <div class="mission-progress" :aria-label="t('copilotview.mission_progress')">
              <span :style="{ width: `${missionProgress}%` }" />
            </div>
          </section>

          <section class="telemetry-section">
            <div class="section-heading telemetry-heading">
              <div>
                <p class="section-label">{{ t('copilotview.telemetry') }}</p>
                <h2>{{ telemetry.linked ? t('copilotview.linked') : t('copilotview.not_linked') }}</h2>
              </div>
              <span class="link-dot" :class="{ 'link-dot--on': telemetry.linked }" />
            </div>

            <dl class="link-grid">
              <div>
                <dt>{{ t('copilotview.command_link') }}</dt>
                <dd>{{ serviceStatus?.links?.command_downlink ? t('copilotview.linked') : t('copilotview.not_linked') }}</dd>
              </div>
              <div>
                <dt>{{ t('copilotview.telemetry_link') }}</dt>
                <dd>{{ serviceStatus?.links?.telemetry_publisher ? t('copilotview.linked') : t('copilotview.not_linked') }}</dd>
              </div>
              <div>
                <dt>{{ t('copilotview.link_rate') }}</dt>
                <dd>{{ formatValue(telemetry.hz, 1, ' Hz') }}</dd>
              </div>
              <div>
                <dt>{{ t('copilotview.battery') }}</dt>
                <dd>{{ formatValue(telemetry.battery.voltage, 2, ' V') }}</dd>
              </div>
            </dl>

            <div class="telemetry-groups">
              <dl>
                <dt>{{ t('copilotview.position') }}</dt>
                <dd><span>{{ t('copilotview.axis_x') }}</span>{{ formatValue(telemetry.position.x, 2, ' m') }}</dd>
                <dd><span>{{ t('copilotview.axis_y') }}</span>{{ formatValue(telemetry.position.y, 2, ' m') }}</dd>
                <dd><span>{{ t('copilotview.axis_z') }}</span>{{ formatValue(telemetry.position.z, 2, ' m') }}</dd>
              </dl>
              <dl>
                <dt>{{ t('copilotview.attitude') }}</dt>
                <dd><span>{{ t('copilotview.roll') }}</span>{{ formatValue(telemetry.attitude.roll, 1, '°') }}</dd>
                <dd><span>{{ t('copilotview.pitch') }}</span>{{ formatValue(telemetry.attitude.pitch, 1, '°') }}</dd>
                <dd><span>{{ t('copilotview.yaw') }}</span>{{ formatValue(telemetry.attitude.yaw, 1, '°') }}</dd>
              </dl>
            </div>
          </section>

          <section class="video-section">
            <div class="video-title-row">
              <p class="section-label">{{ t('copilotview.live_video') }}</p>
              <span>{{ primaryStream?.hostname || '--' }}</span>
            </div>
            <div class="video-stage">
              <video
                ref="videoEl"
                autoplay
                muted
                playsinline
                @playing="onVideoPlaying"
                @error="onVideoError"
              />
              <p v-if="!videoPlaying" class="video-placeholder">
                {{ videoFailed ? t('copilotview.stream_unavailable') : t('copilotview.stream_connecting') }}
              </p>
            </div>
          </section>
        </aside>
      </div>
    </template>
  </ViewComposer>
</template>

<style scoped>
.copilot-page {
  position: absolute;
  inset: 0;
  z-index: 6;
  display: grid;
  grid-template-columns: minmax(360px, 1.15fr) minmax(340px, 0.85fr);
  padding: 20px 80px;
  box-sizing: border-box;
  background: #f4f6f8;
  color: #18202a;
  pointer-events: auto;
  letter-spacing: 0;
}

.chat-pane,
.operations-pane {
  min-width: 0;
  background: #ffffff;
  overflow: hidden;
}

.chat-pane {
  display: flex;
  flex-direction: column;
  border-right: 1px solid #dce1e6;
}

.pane-header,
.section-heading,
.video-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.pane-header {
  min-height: 72px;
  padding: 14px 20px;
  border-bottom: 1px solid #e4e8ec;
  box-sizing: border-box;
}

h1,
h2,
p {
  margin: 0;
}

h1 {
  margin-top: 3px;
  font-size: 1.15rem;
  line-height: 1.25;
}

h2 {
  margin-top: 3px;
  font-size: 0.98rem;
  line-height: 1.3;
}

.section-label {
  color: #6b7480;
  font-size: 0.7rem;
  font-weight: 700;
  text-transform: uppercase;
}

.connection-state {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  flex-shrink: 0;
  font-size: 0.76rem;
  color: #69737e;
}

.connection-state::before {
  content: '';
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #c43737;
}

.connection-state--connected::before {
  background: #18864b;
}

.connection-state--connecting::before {
  background: #d18a18;
}

.messages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 22px 20px;
}

.message-row {
  display: flex;
  align-items: flex-end;
  gap: 9px;
  margin-bottom: 15px;
}

.message-row--user {
  justify-content: flex-end;
}

.avatar {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  flex: 0 0 34px;
}

.message-bubble {
  max-width: min(72%, 620px);
  padding: 10px 13px;
  border-radius: 6px;
  background: #edf0f3;
  color: #202832;
}

.message-bubble--user {
  background: #263847;
  color: #ffffff;
}

.message-bubble p {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 0.9rem;
  line-height: 1.55;
}

.message-bubble time {
  display: block;
  margin-top: 5px;
  text-align: right;
  font-size: 0.65rem;
  opacity: 0.62;
}

.chat-error,
.inline-error {
  color: #b4232e;
  font-size: 0.76rem;
}

.composer {
  min-height: 68px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  border-top: 1px solid #e4e8ec;
  box-sizing: border-box;
}

.composer textarea {
  flex: 1;
  min-width: 0;
  min-height: 40px;
  max-height: 104px;
  resize: vertical;
  border: 1px solid #cbd2d9;
  border-radius: 6px;
  padding: 9px 11px;
  box-sizing: border-box;
  font: inherit;
  font-size: 0.88rem;
  line-height: 1.4;
  outline: none;
}

.composer textarea:focus {
  border-color: #355b75;
  box-shadow: 0 0 0 2px rgba(53, 91, 117, 0.14);
}

.send-button {
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  flex: 0 0 40px;
  border: 0;
  border-radius: 50%;
  color: #ffffff;
  background: #263847;
  cursor: pointer;
}

.send-button:disabled {
  background: #aab2ba;
  cursor: default;
}

.operations-pane {
  overflow-y: auto;
}

.operations-pane > section {
  padding: 18px 20px;
  border-bottom: 1px solid #e4e8ec;
}

.section-copy {
  margin-top: 9px;
  color: #65707b;
  font-size: 0.78rem;
  line-height: 1.45;
}

.inline-error {
  margin-top: 8px;
}

.gate-switch {
  position: relative;
  width: 46px;
  height: 26px;
  flex: 0 0 46px;
  border: 0;
  border-radius: 13px;
  background: #aeb6be;
  cursor: pointer;
  transition: background 0.15s ease;
}

.gate-switch span {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #ffffff;
  transition: transform 0.15s ease;
}

.gate-switch--on {
  background: #18864b;
}

.gate-switch--on span {
  transform: translateX(20px);
}

.gate-switch:disabled {
  opacity: 0.55;
  cursor: wait;
}

.telemetry-heading {
  margin-bottom: 15px;
}

.mission-progress {
  height: 6px;
  margin-top: 12px;
  overflow: hidden;
  background: #e3e7ea;
  border-radius: 3px;
}

.recognition-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 12px;
}

.recognition-card {
  min-width: 0;
  min-height: 104px;
  padding: 10px;
  box-sizing: border-box;
  border: 1px solid #dfe4e8;
  border-radius: 6px;
  background: #f8f9fa;
}

.recognition-card--ok {
  border-color: #9ccbb0;
  background: #f1f8f4;
}

.recognition-card--alert {
  border-color: #dc999e;
  background: #fff4f4;
}

.recognition-card__heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: #68727c;
  font-size: 0.68rem;
}

.recognition-card__heading strong {
  color: #3b4650;
  font-variant-numeric: tabular-nums;
}

.recognition-card p {
  margin-top: 10px;
  min-height: 2.5em;
  color: #202832;
  font-size: 0.82rem;
  font-weight: 700;
  line-height: 1.25;
  overflow-wrap: anywhere;
}

.recognition-card small {
  display: block;
  margin-top: 6px;
  color: #737d87;
  font-size: 0.66rem;
  overflow-wrap: anywhere;
}

.mission-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.mission-progress span {
  display: block;
  height: 100%;
  background: #18864b;
  transition: width 0.2s ease;
}

.link-dot {
  width: 10px;
  height: 10px;
  flex: 0 0 10px;
  border-radius: 50%;
  background: #c43737;
}

.link-dot--on {
  background: #18864b;
  box-shadow: 0 0 0 4px rgba(24, 134, 75, 0.12);
}

.link-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  margin: 0;
  border-top: 1px solid #e5e9ed;
  border-left: 1px solid #e5e9ed;
}

.link-grid > div {
  padding: 9px 10px;
  border-right: 1px solid #e5e9ed;
  border-bottom: 1px solid #e5e9ed;
}

dt {
  color: #717b85;
  font-size: 0.68rem;
}

dd {
  margin: 4px 0 0;
  color: #202832;
  font-size: 0.83rem;
  font-weight: 650;
}

.telemetry-groups {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 20px;
  margin-top: 16px;
}

.telemetry-groups dl {
  margin: 0;
}

.telemetry-groups dt {
  margin-bottom: 7px;
  font-weight: 700;
  color: #4d5863;
}

.telemetry-groups dd {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 3px 0;
  font-variant-numeric: tabular-nums;
}

.telemetry-groups dd span {
  color: #7a848e;
  font-weight: 400;
}

.video-title-row {
  margin-bottom: 10px;
}

.video-title-row > span {
  min-width: 0;
  color: #65707b;
  font-size: 0.72rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.video-stage {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  display: grid;
  place-items: center;
  overflow: hidden;
  background: #11161b;
}

.video-stage video {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.video-placeholder {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  color: #aab3bc;
  font-size: 0.78rem;
  pointer-events: none;
}

@media (max-width: 900px) {
  .copilot-page {
    display: block;
    padding: 12px 80px;
    overflow-y: auto;
  }

  .chat-pane {
    min-height: 62vh;
    border-right: 0;
    border-bottom: 1px solid #dce1e6;
  }

  .operations-pane {
    overflow: visible;
  }
}

@media (max-width: 560px) {
  .copilot-page {
    padding: 8px 80px;
  }

  .pane-header,
  .operations-pane > section {
    padding-left: 14px;
    padding-right: 14px;
  }

  .messages {
    padding: 16px 14px;
  }

  .message-bubble {
    max-width: 82%;
  }

  .telemetry-groups {
    grid-template-columns: 1fr;
    gap: 14px;
  }

  .recognition-grid {
    grid-template-columns: 1fr;
  }
}
</style>
