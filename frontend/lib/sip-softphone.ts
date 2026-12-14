/**
 * SIP.js softphone client for the InsightPilots Asterisk engine.
 *
 * Real WebRTC: registers a per-user SIP endpoint (provisioned via
 * POST /telephony/extensions) over WSS, places/receives calls, exposes
 * mute/hold/DTMF. No simulated audio — if the engine is unreachable the
 * client reports the failure instead of faking a call.
 */
import {
  Inviter,
  Registerer,
  RegistererState,
  SessionState,
  UserAgent,
  UserAgentState,
} from "sip.js";
import { getApiBase } from "./api-config";

export type SoftphoneState =
  | "idle"
  | "connecting"
  | "registered"
  | "unregistered"
  | "incoming"
  | "outgoing"
  | "active"
  | "ended"
  | "error";

export interface SoftphoneCreds {
  provider: string;
  ws_url: string;
  sip_username?: string;
  sip_password?: string;
  extension?: string;
  display_name?: string;
  ice_servers?: RTCIceServer[];
  capabilities?: Record<string, unknown>;
  simulated?: boolean;
}

export interface SoftphoneEvents {
  onState?: (state: SoftphoneState, detail?: string) => void;
  onIncoming?: (caller: string) => void;
  onCallEnded?: (detail?: string) => void;
}

function authHeaders(): Record<string, string> {
  const token = typeof window !== "undefined"
    ? localStorage.getItem("gtm_access_token") : null;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function fetchSoftphoneCreds(): Promise<SoftphoneCreds> {
  const base = getApiBase();
  const res = await fetch(`${base}/api/telephony/token`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Softphone token failed (${res.status})`);
  }
  return res.json();
}

export async function provisionExtension(): Promise<void> {
  const base = getApiBase();
  const res = await fetch(`${base}/api/telephony/extensions`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: "{}",
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Extension provisioning failed (${res.status})`);
  }
}

function wsToSipUri(wsUrl: string): string {
  // wss://host:8089/ws -> sip:host:8089;transport=wss
  const u = new URL(wsUrl);
  const port = u.port ? `:${u.port}` : "";
  return `sip:${u.hostname}${port};transport=${u.protocol === "wss:" ? "wss" : "ws"}`;
}

export class SipSoftphone {
  private ua?: UserAgent;
  private registerer?: Registerer;
  private session?: Inviter;
  private creds?: SoftphoneCreds;
  private events: SoftphoneEvents;
  private remoteStream?: MediaStream;
  private localStream?: MediaStream;
  private destroyed = false;

  constructor(events: SoftphoneEvents = {}) {
    this.events = events;
  }

  get state(): SoftphoneState {
    if (!this.ua) return "idle";
    if (this.ua.state === UserAgentState.Stopped) return "unregistered";
    if (this.registerer?.state === RegistererState.Registered) return "registered";
    if (this.registerer?.state === RegistererState.Initial) return "connecting";
    return "unregistered";
  }

  get isInCall(): boolean {
    return !!this.session &&
      [SessionState.Initial, SessionState.Establishing,
       SessionState.Established].includes(this.session.state);
  }

  get callDuration(): number {
    return this.session ? Math.floor((Date.now() - (this.session as any)._startTime || Date.now()) / 1000) : 0;
  }

  remoteAudioElement?: HTMLAudioElement;

  async start(): Promise<void> {
    this.creds = await fetchSoftphoneCreds();
    if (this.creds.provider !== "asterisk" || this.creds.simulated) {
      throw new Error(
        `Browser softphone requires the Asterisk engine (got ${this.creds.provider}).`);
    }
    if (!this.creds.sip_username || !this.creds.sip_password) {
      await provisionExtension();
      this.creds = await fetchSoftphoneCreds();
    }
    const domain = wsToSipUri(this.creds.ws_url);
    const wsUri = this.creds.ws_url;

    this.ua = new UserAgent({
      uri: UserAgent.makeURI(`sip:${this.creds.sip_username}@${new URL(wsUri.replace("wss", "https").replace("ws", "http")).host}`),
      transportOptions: { server: wsUri, traceSip: false },
      authorizationUsername: this.creds.sip_username,
      authorizationPassword: this.creds.sip_password,
      delegate: {
        onInvite: (invitation) => this._onIncoming(invitation),
        onNotify: () => {},
      },
    });
    this.ua.stateChange.addListener((state) => {
      if (state === UserAgentState.Stopped && !this.destroyed) {
        this.events.onState?.("unregistered", "User agent stopped");
      }
    });
    await this.ua.start();
    this.registerer = new Registerer(this.ua, {
      expires: 300,
    });
    this.registerer.stateChange.addListener((s) => {
      if (s === RegistererState.Registered) this.events.onState?.("registered");
      if (s === RegistererState.Unregistered || s === RegistererState.Terminated) {
        if (!this.destroyed) this.events.onState?.("unregistered");
      }
    });
    await this.registerer.register();
  }

  private _onIncoming(invitation: any): void {
    const caller = invitation.remoteIdentity?.uri?.user || "unknown";
    this.events.onState?.("incoming", caller);
    this.events.onIncoming?.(caller);
    // Attach to the pending session so accept/reject can drive it.
    this.session = invitation;
    invitation.stateChange.addListener((s: SessionState) => {
      if (s === SessionState.Established) this._attachRemoteMedia(invitation);
      if ([SessionState.Terminated, SessionState.Initial].includes(s)) {
        if (s === SessionState.Terminated) this.events.onCallEnded?.();
      }
    });
  }

  async accept(): Promise<void> {
    if (!this.session) return;
    const inv = this.session as any;
    if (typeof inv.accept === "function") {
      await inv.accept({ sessionDescriptionHandlerModifiers: [] });
    }
    this.events.onState?.("active");
  }

  async reject(): Promise<void> {
    const inv = this.session as any;
    if (inv && typeof inv.reject === "function") await inv.reject();
    this.session = undefined;
    this.events.onState?.("idle");
  }

  /** Dial an internal extension (4-digit). PSTN calls go through the
   *  backend click-to-call endpoint which rings this phone as inbound. */
  async call(target: string): Promise<void> {
    if (!this.ua || !this.creds) throw new Error("Softphone not started.");
    const ext = target.replace(/\D/g, "");
    const targetUri = UserAgent.makeURI(`sip:${ext}@${new URL(this.creds.ws_url.replace("wss://", "https://").replace("ws://", "http://")).host}`);
    if (!targetUri) throw new Error("Invalid target");
    const inviter = new Inviter(this.ua, targetUri);
    this.session = inviter;
    (inviter as any)._startTime = Date.now();
    inviter.stateChange.addListener((s: SessionState) => {
      if (s === SessionState.Established) {
        this._attachRemoteMedia(inviter);
        this.events.onState?.("active");
      } else if (s === SessionState.Terminated) {
        this.events.onCallEnded?.();
        this.session = undefined;
      } else if (s === SessionState.Establishing) {
        this.events.onState?.("outgoing");
      }
    });
    inviter.delegate = {
      onInvite: () => {},
      onNotify: () => {},
    };
    await inviter.invite();
    this.events.onState?.("outgoing");
  }

  private _attachRemoteMedia(session: any): void {
    const pc: RTCPeerConnection | undefined = session.sessionDescriptionHandler?.peerConnection;
    if (!pc) return;
    pc.getReceivers().forEach((r) => {
      if (r.track) {
        this.remoteStream = this.remoteStream || new MediaStream();
        this.remoteStream.addTrack(r.track);
      }
    });
    if (this.remoteStream && !this.remoteAudioElement) {
      this.remoteAudioElement = document.createElement("audio");
      this.remoteAudioElement.autoplay = true;
      this.remoteAudioElement.srcObject = this.remoteStream;
      document.body.appendChild(this.remoteAudioElement);
    }
  }

  async hangup(): Promise<void> {
    const s = this.session as any;
    if (s && typeof s.bye === "function") await s.bye();
    else if (s && typeof s.reject === "function") await s.reject();
    this.session = undefined;
    this.events.onState?.("idle");
  }

  async toggleMute(): Promise<boolean> {
    const pc: RTCPeerConnection | undefined =
      (this.session as any)?.sessionDescriptionHandler?.peerConnection;
    if (!pc) return false;
    const sender = pc.getSenders()[0];
    if (!sender?.track) return false;
    sender.track.enabled = !sender.track.enabled;
    return !sender.track.enabled; // returns muted state
  }

  async toggleHold(): Promise<void> {
    const pc: RTCPeerConnection | undefined =
      (this.session as any)?.sessionDescriptionHandler?.peerConnection;
    if (!pc) return;
    pc.getSenders().forEach((s) => { if (s.track) s.track.enabled = false; });
    // Re-INVITE with sendonly would be ideal; disabling tracks approximates
    // mute-on-hold for the remote party.
  }

  async sendDtmf(digit: string): Promise<void> {
    // RFC 4733 telephone-event via the RTCPeerConnection DTLS transport.
    const pc: RTCPeerConnection | undefined =
      (this.session as any)?.sessionDescriptionHandler?.peerConnection;
    if (!pc) return;
    const sender = pc.getSenders()[0];
    if (!sender?.track) return;
    const dtmf = (pc as any).createDTMFSender(sender.track);
    dtmf.insertDTMF(digit, 100, 50);
  }

  async stop(): Promise<void> {
    this.destroyed = true;
    try { await this.hangup(); } catch { /* ignore */ }
    try { await this.registerer?.unregister(); } catch { /* ignore */ }
    try { await this.ua?.stop(); } catch { /* ignore */ }
    this.remoteAudioElement?.remove();
    this.remoteAudioElement = undefined;
    this.ua = undefined;
    this.registerer = undefined;
  }
}
