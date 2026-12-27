import { Voice, speak } from "./voice";
import { events, labels, stages } from "./events";
import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  CloudSun, Users,
  Sparkles,
  MapPin,
  ArrowUp,
  ShoppingBag,
  Plus,
  Minus,
  Check,
  UserRound,
  ChevronDown,
  Search,
  Store,
  Leaf,
  Clock,
  Star,
  X,
  ArrowRight,
  Flame,
  LogOut,
  Utensils,
  ShieldCheck,
  LoaderCircle,
  Trash2,
} from "lucide-react";
import { Bowl } from "./art";
import "./style.css";

type Profile = {
  city: string;
  diet: string;
  budget: number;
  address: string;
  allergens: string[];
  lat?: number;
  lng?: number;
};
type Dish = {
  dish_id: string;
  name: string;
  price: number;
  eta_minutes: number;
  veg_type: string;
  spice_level: number;
  allergens: string[];
  quantity: number;
};
type Restaurant = {
  restaurant_id: string;
  name: string;
  cuisine: string;
  rating: number;
  dishes: Dish[];
};
type Cart = {
  total: number;
  items: Dish[];
  eta_minutes: number;
  restaurant_id?: string;
};
type Message = {
  mine?: boolean;
  text: string;
  tools?: string[];
  preview?: Cart;
};
const defaults: Profile = {
  city: "Bengaluru",
  diet: "veg",
  budget: 500,
  address: "",
  allergens: [],
};
const empty: Cart = { total: 0, items: [], eta_minutes: 0 };
const cities = ["Bengaluru", "Delhi", "Mumbai", "Pune", "Chennai", "Hyderabad"];
const diets: Record<string, string> = {
  veg: "Vegetarian",
  jain: "Jain",
  nonveg: "Non-vegetarian",
  eggetarian: "Eggetarian",
};
const allergens = [
  "peanut",
  "gluten",
  "tree_nut",
  "dairy",
  "soy",
  "egg",
  "shellfish",
];
const currency = (n: number) => "₹" + n.toLocaleString("en-IN");
function mealSuggestion() {
  const hour = Number(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit",
      hourCycle: "h23",
    }).format(new Date()),
  );
  if (hour >= 5 && hour < 11) return ["Breakfast dosa", "Find dosa"];
  if (hour >= 11 && hour < 16) return ["Lunch biryani", "Find biryani"];
  if (hour >= 16 && hour < 19) return ["Evening dessert", "Find dessert"];
  return ["Dinner paneer", "Find paneer"];
}
const presets = [
  ["Spicy under ₹300", "Find something spicy under 300"],
  ["Quick delivery", "Find dosa within 30 minutes"],
  mealSuggestion(),
  ["Weather picks", "Weather picks"],
];
const icons = [Flame, Clock, Utensils, CloudSun];

type Activity = { name: string; ok?: boolean; ms?: number };
function App() {
  const [readAloud, setReadAloud] = useState(false);
  const [steps, setSteps] = useState<Activity[]>([]);
  const [partial, setPartial] = useState("");
  const [connection, setConnection] = useState("");
  const [profile, setProfile] = useState(defaults),
    [draft, setDraft] = useState(defaults);
  const [token, setToken] = useState(sessionStorage.twiggy || ""),
    [kind, setKind] = useState(sessionStorage.kind || "");
  const [join, setJoin] = useState(() => new URLSearchParams(location.hash.slice(1)).get("group") || "");
  const [shared, setShared] = useState<{restaurant:string; city:string; total:number; dishes:Dish[]}>();
  const [link, setLink] = useState(sessionStorage.groupLink || "");
  const [notice, setNotice] = useState("");
  const [panel, setPanel] = useState(join ? "join" : ""),
    [view, setView] = useState("chat"),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const [messages, setMessages] = useState<Message[]>([]),
    [input, setInput] = useState(""),
    [pending, setPending] = useState(false),
    [mode, setMode] = useState("");
  const [cart, setCart] = useState<Cart>(empty),
    [restaurants, setRestaurants] = useState<Restaurant[]>([]),
    [query, setQuery] = useState(""),
    [order, setOrder] = useState(sessionStorage.order || ""),
    [status, setStatus] = useState("");
  const end = useRef<HTMLDivElement>(null),
    dialog = useRef<HTMLDialogElement>(null);
  const count = cart.items.reduce((total, item) => total + item.quantity, 0);
  function logout() {
    for (const k of ["twiggy", "kind", "order", "groupLink"]) sessionStorage.removeItem(k);
    location.reload();
  }
  async function api(
    path: string,
    method = "GET",
    body?: unknown,
    key = token,
  ) {
    const res = await fetch("/api/" + path, {
      method,
      headers: {
        "Content-Type": "application/json",
        ...(key ? { Authorization: "Bearer " + key } : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      if (res.status === 401 && key && !path.startsWith("auth/")) {
        sessionStorage.removeItem("twiggy");
        setToken("");
        setCart(empty);
        setMessages([]);
        setPending(false);
        setOrder("");
        sessionStorage.removeItem("order");
      }
      const d = data.detail;
      throw Error(
        Array.isArray(d)
          ? d.map((x) => x.msg).join(". ")
          : d?.reason || d || "Request failed. Please retry.",
      );
    }
    return data;
  }
  async function run(task: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Connection failed");
    } finally {
      setBusy(false);
    }
  }
  function remember(key: string, type: string) {
    sessionStorage.twiggy = key;
    sessionStorage.kind = type;
    setToken(key);
    setKind(type);
  }
  async function ensure() {
    if (token) return token;
    const data = await api("eval/token", "POST", profile);
    remember(data.token, "demo");
    return data.token;
  }
  async function refresh(key: string) {
    setCart(await api("cart", "GET", undefined, key));
  }
  useEffect(() => {
    if (token)
      void run(async () => {
        setProfile(await api("profile"));
        await refresh(token);
      });
  }, []);
  useEffect(() => {
    if (panel) dialog.current?.showModal();
    else dialog.current?.close();
  }, [panel]);
  useEffect(() => {
    if (view === "chat" && messages.length)
      end.current?.scrollIntoView({ block: "nearest" });
  }, [messages, view, pending, partial, steps]);
  useEffect(() => {
    if (!order || !token) return;
    const abort = new AbortController();
    let last = "",
      terminal = false,
      timer: number;
    setStatus("");
    async function listen() {
      try {
        await events(
          "orders/" + order + "/events",
          token,
          (kind, data) => {
            if (
              kind !== "order" ||
              abort.signal.aborted ||
              data.order_id !== order
            )
              return;
            terminal = ["CANCELLED", "DELIVERED"].includes(data.status);
            setConnection(terminal ? "Complete" : "Live");
            if (last === data.status) return;
            setStatus(data.status);
            last = data.status;
            if (data.status !== "PLACED") {
              setMessages((old) => [
                ...old,
                { text: stages[data.status] + " · #" + order.slice(0, 7) },
              ]);
            }
          },
          abort.signal,
        );
      } catch (e) {
        if (e instanceof Error && e.message.startsWith("Session expired")) {
          setConnection("Sign in again");
          return;
        }
      }
      if (!terminal && !abort.signal.aborted) {
        setConnection("Reconnecting…");
        timer = window.setTimeout(listen, 3000);
      }
    }
    setConnection("Connecting…");
    void listen();
    return () => {
      abort.abort();
      window.clearTimeout(timer);
    };
  }, [order, token]);
  function forgetLink() {
    sessionStorage.removeItem("groupLink");
    setLink("");
    setNotice("");
  }
  useEffect(() => {
    function incoming() {
      const code = new URLSearchParams(location.hash.slice(1)).get("group");
      if (code) {
        setJoin(code);
        setShared(undefined);
        setNotice("");
        setPanel("join");
      }
    }
    window.addEventListener("hashchange", incoming);
    return () => window.removeEventListener("hashchange", incoming);
  }, []);
  useEffect(() => {
    if (!link || !token || busy) return;
    let cancelled = false;
    const id = setInterval(async () => {
      try {
        const next: Cart = await api("cart");
        if (cancelled) return;
        if (!next.items.length) forgetLink();
        if (JSON.stringify(cart.items) !== JSON.stringify(next.items)) {
          setCart(next);
          setPending(false);
          setNotice("Cart updated. Review the new total before checkout.");
        }
      } catch {
        if (!cancelled) setNotice("Could not refresh. Retrying…");
      }
    }, 5000);
    return () => { cancelled = true; clearInterval(id); };
  }, [link,token,busy,cart]);
  function groupMenu(dish?: Dish) {
    void run(async () => {
      const key = await ensure();
      if (dish) {
        await api("group/items","POST",{code:join,dish_id:dish.dish_id},key);
        setNotice("Added " + dish.name + " to the host’s cart.");
      }
      setShared(await api("group/menu","POST",{code:join},key));
    });
  }
  function inviteFriends() {
    void run(async () => {
      const data = await api("group/invite","POST");
      const url = location.origin + "/#group=" + data.code;
      sessionStorage.groupLink = url;
      setLink(url);
      setNotice("");
    });
  }
  function open(name: string) {
    setDraft(profile);
    setError("");
    setPanel(name);
  }
  function send(value: string) {
    const msg = value.trim();
    if (!msg || busy) return;
    setPanel("");
    setView("chat");
    setInput("");
    setPending(false);
    setMessages((old) => [...old, { mine: true, text: msg }]);
    void run(async () => {
      const key = await ensure();
      let data: any;
      try {
        await events(
          "chat/stream",
          key,
          (type, item) => {
            if (type === "tool_start")
              setSteps((old) => [...old, { name: item.name }]);
            if (type === "tool_end")
              setSteps((old) => [...old.slice(0, -1), item]);
            if (type === "delta") setPartial((old) => old + item.text);
            if (type === "cart") setCart(item);
            if (type === "done") data = item;
            if (type === "failed") throw Error(item.message);
          },
          undefined,
          msg,
        );
        if (!data)
          throw Error(
            "Chat stopped. Check the cart and order before trying again.",
          );
      } catch (e) {
        await refresh(key).catch(() => {});
        throw e;
      } finally {
        setPartial("");
        setSteps([]);
      }
      if (readAloud) speak(data.reply);
      setMode(data.mode);
      setPending(data.awaiting_confirmation);
      setMessages((old) => [
        ...old,
        {
          text: data.reply,
          tools: data.tools,
          preview: data.awaiting_confirmation ? data.cart : undefined,
        },
      ]);
      if (data.last_order_id) {
        setOrder(data.last_order_id);
        sessionStorage.order = data.last_order_id;
        if (data.tools.includes("cancel_order")) setStatus("CANCELLED");
      }
      await refresh(key);
    });
  }
  function browse(q = "") {
    setView("browse");
    setQuery(q);
    setPanel("");
    void run(async () => {
      const key = await ensure();
      setRestaurants(
        await api(
          "restaurants?q=" + encodeURIComponent(q),
          "GET",
          undefined,
          key,
        ),
      );
    });
  }
  function change(d: Dish, n: number, add = false) {
    void run(async () => {
      const key = await ensure();
      const result = add
        ? await api(
            "cart/items",
            "POST",
            { dish_id: d.dish_id, quantity: 1 },
            key,
          )
        : await api("cart", "PATCH", { quantities: { [d.dish_id]: n } }, key);
      setCart(result);
      setPending(false);
    });
  }
  async function account(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    await run(async () => {
      if (panel === "profile") {
        if (token) await api("profile", "PUT", draft);
        forgetLink();
        setShared(undefined);
        setProfile(draft);
        setPending(false);
        setRestaurants([]);
        setView("chat");
        setPanel("");
        if (token) await refresh(token);
        return;
      }
      const result = await api(
        "auth/" + panel,
        "POST",
        panel === "signup" ? { ...fields, profile: draft } : fields,
        "",
      );
      forgetLink();
      setShared(undefined);
      remember(result.token, "account");
      setProfile(await api("profile", "GET", undefined, result.token));
      setCart(empty);
      setPending(false);
      setOrder("");
      sessionStorage.removeItem("order");
      setMessages([]);
      setRestaurants([]);
      setView("chat");
      setPanel("");
      await refresh(result.token);
    });
  }
  const cartPanel = (
    <div className="cart">
      <div className="row">
        <h2>Your cart</h2>
        <ShoppingBag size={22} />
      </div>
      {order && (
        <div className="tracking">
          <b>Order #{order.slice(0, 7)}</b>
          <span className="live">{connection}</span>
          <p>{stages[status] || "Checking status…"}</p>
          {status && status !== "CANCELLED" && (
            <div className="progress">
              {Object.keys(stages)
                .slice(0, 5)
                .map((stage, i) => (
                  <span
                    key={stage}
                    title={stages[stage]}
                    className={
                      i <= Object.keys(stages).indexOf(status) ? "reached" : ""
                    }
                  />
                ))}
            </div>
          )}
          <button onClick={() => send("track order")}>Track order</button>
          {["PLACED", "ACCEPTED"].includes(status) && (
            <button
              onClick={() => {
                if (confirm("Cancel this order?")) send("cancel my order");
              }}
            >
              Cancel order
            </button>
          )}
        </div>
      )}
      {!count ? (
        <div className="empty">
          <div className="bag">
            <ShoppingBag size={38} />
            <Sparkles size={19} />
          </div>
          <h3>Your bag is empty</h3>
          <p>
            Ask Genie for ideas or explore
            <br /> nearby restaurants.
          </p>
          <button onClick={() => browse()}>
            Browse restaurants <ArrowRight size={16} />
          </button>
        </div>
      ) : (
        <>
          {cart.items.map((d) => (
            <div className="item" key={d.dish_id}>
              <b>{d.name}</b>
              <div className="row mt-3">
                <div className="step">
                  <button
                    aria-label={"Remove one " + d.name}
                    onClick={() => change(d, d.quantity - 1)}
                  >
                    <Minus size={15} />
                  </button>
                  {d.quantity}
                  <button
                    aria-label={"Add one " + d.name}
                    onClick={() => change(d, d.quantity + 1)}
                  >
                    <Plus size={15} />
                  </button>
                </div>
                {currency(d.price * d.quantity)}
              </div>
            </div>
          ))}
          <div className="row py-4">
            <b>Total</b>
            <strong>{currency(cart.total)}</strong>
          </div>
          <p>Estimated arrival · {cart.eta_minutes} min</p>
          <button
            className="primary w-full mt-4"
            onClick={() => send("checkout")}
          >
            Review order <ArrowRight size={17} />
          </button>
          <div className="group-box">
            {link ? <>
              <strong>Group order · Invite friends</strong>
              <p>Anyone with the link can add dishes for 30 minutes. Only you can check out.</p>
              <input readOnly aria-label="Group invitation link" value={link} onFocus={e=>e.target.select()} />
              <div className="row">
                <button onClick={async () => {
                  try { await navigator.clipboard.writeText(link); setNotice("Link copied"); }
                  catch { setNotice("Select and copy the link above."); }
                }}>Copy link</button>
                <button onClick={()=>void run(async()=>{await api("group/invite","DELETE");forgetLink();})}>Close link</button>
              </div>
              <small role="status">{notice}</small>
            </> : <button onClick={inviteFriends}><Users size={17}/> Start group order</button>}
          </div>
          <button className="small mt-3" onClick={() => send("clear cart")}>
            <Trash2 size={14} />
            Clear cart
          </button>
        </>
      )}
      <div className="safety">
        <ShieldCheck size={20} />
        <div>
          <b>Order protection</b>
          <p>We check your diet and listed allergens before checkout.</p>
        </div>
      </div>
    </div>
  );
  return (
    <>
      <header>
        <div className="wrap row">
          <button className="brand" onClick={() => setView("chat")}>
            <span>
              <Sparkles size={21} />
            </span>
            Twiggy<span className="genie">Genie</span>
          </button>
          <button className="location" onClick={() => open("profile")}>
            <MapPin size={16} />
            {profile.city}
            <ChevronDown size={14} />
          </button>
          <div className="flex gap-3 items-center">
            <button
              className="mobile"
              aria-label="Cart"
              onClick={() => open("cart")}
            >
              <ShoppingBag size={20} />
              {count}
            </button>
            {kind !== "account" ? (
              <button className="signin" onClick={() => open("login")}>
                <UserRound size={16} />
                Sign in
              </button>
            ) : (
              <button aria-label="Edit profile" onClick={() => open("profile")}>
                <UserRound />
              </button>
            )}
            {token && (
              <button aria-label="Sign out" onClick={logout}>
                <LogOut size={17} />
              </button>
            )}
          </div>
        </div>
      </header>
      <main className="wrap">
        <div className="row nav">
          <nav>
            <button
              className={view === "chat" ? "active" : ""}
              onClick={() => setView("chat")}
            >
              <Sparkles size={17} />
              Ask Genie
            </button>
            <button
              className={view === "browse" ? "active" : ""}
              onClick={() => browse()}
            >
              <Store size={17} />
              Restaurants
            </button>
          </nav>
          <button
            className="pref"
            data-city={profile.city}
            onClick={() => open("profile")}
          >
            <Leaf size={15} />
            {diets[profile.diet]} · {currency(profile.budget)} budget
            {profile.allergens.length
              ? " · " + profile.allergens.length + " excluded"
              : ""}
            <ChevronDown size={15} />
          </button>
        </div>
        {join && <button className="signin mt-3" onClick={()=>open("join")}><Users size={16}/> Open group invitation</button>}
        {error && !panel && (
          <div className="error" role="alert">
            {error}
            <button onClick={() => setError("")}>
              <X size={16} />
            </button>
          </div>
        )}
        <div className="layout">
          <section>
            {view === "chat" ? (
              <>
                {!messages.length ? (
                  <>
                    <div className="hero">
                      <div>
                        <span className="eyebrow">
                          <Sparkles size={14} /> YOUR FOOD ASSISTANT
                        </span>
                        <h1>
                          What are you
                          <br />
                          <i>craving?</i>
                        </h1>
                        <p>Tell me your mood, budget or favourite dish.</p>
                      </div>
                      <Bowl />
                    </div>
                    <h3 className="mt-7 mb-3">Try asking Genie</h3>
                    <div className="suggestions">
                      {token && (
                        <button onClick={() => send("my usual")}>
                          <Star size={17} />
                          My usual
                        </button>
                      )}
                      {presets.map(([label, text], i) => {
                        const Icon = icons[i];
                        return (
                          <button key={text} onClick={() => send(text)}>
                            <Icon size={19} />
                            {label}
                          </button>
                        );
                      })}
                    </div>
                    <p className="hint mt-2">City weather by <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className="underline">Open-Meteo</a></p>
                  </>
                ) : (
                  <div className="history" aria-live="polite">
                    {messages.map((m, i) => (
                      <article key={i} className={m.mine ? "mine" : "bot"}>
                        {!m.mine && (
                          <b>
                            <Sparkles size={16} /> Genie
                          </b>
                        )}
                        <div>{m.text}</div>
                        {m.preview && (
                          <div className="receipt">
                            {m.preview.items.map((d) => (
                              <div className="row" key={d.dish_id}>
                                <span>
                                  {d.quantity} × {d.name}
                                </span>
                                <b>{currency(d.quantity * d.price)}</b>
                              </div>
                            ))}
                            <div className="row">
                              <b>Total</b>
                              <b>{currency(m.preview.total)}</b>
                            </div>
                          </div>
                        )}
                        {m.tools?.length ? (
                          <details>
                            <summary>{m.tools.length} tool calls</summary>
                            {m.tools.map((t, j) => (
                              <code key={j}>
                                {j + 1}. {labels[t]} · {t}
                              </code>
                            ))}
                          </details>
                        ) : null}
                      </article>
                    ))}
                    {steps.length > 0 && (
                      <div className="activity">
                        {steps.map((step, i) => (
                          <div key={i}>
                            {step.ok === undefined ? (
                              <LoaderCircle
                                size={15}
                                className="animate-spin"
                              />
                            ) : step.ok ? (
                              <Check size={15} />
                            ) : (
                              <X size={15} />
                            )}
                            {labels[step.name] || step.name}
                            <small>
                              {step.ms != null ? step.ms + " ms" : ""}
                            </small>
                          </div>
                        ))}
                      </div>
                    )}
                    {partial && <article className="bot">{partial}</article>}
                    {busy && !steps.length && !partial && (
                      <p className="flex gap-2">
                        <LoaderCircle className="animate-spin" /> Genie is
                        working…
                      </p>
                    )}
                    {pending && (
                      <div className="flex gap-3">
                        <button className="primary" onClick={() => send("yes")}>
                          <Check size={17} />
                          Yes, confirm
                        </button>
                        <button className="signin" onClick={() => send("no")}>
                          No, go back
                        </button>
                      </div>
                    )}
                    <div ref={end} />
                  </div>
                )}
                <form
                  className="composer"
                  onSubmit={(e) => {
                    e.preventDefault();
                    send(input);
                  }}
                >
                  <input
                    maxLength={1200}
                    aria-label="Message Genie"
                    placeholder="Ask for a dish or describe a craving…"
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                  />
                  <button disabled={busy || !input.trim()} aria-label="Send">
                    <ArrowUp />
                  </button>
                </form>
                <Voice
                  write={setInput}
                  enabled={readAloud}
                  toggle={() => setReadAloud(!readAloud)}
                  busy={busy}
                />
                <p className="hint">
                  {mode === "offline"
                    ? "Offline demo · Limited vocabulary. "
                    : ""}
                  {kind !== "account" ? "Guest session · " : ""}Simulated orders
                  only. You confirm before checkout.
                </p>
              </>
            ) : (
              <>
                <form
                  className="composer mt-0"
                  onSubmit={(e) => {
                    e.preventDefault();
                    browse(query);
                  }}
                >
                  <Search size={21} />
                  <input
                    aria-label="Search menu"
                    placeholder="Search dishes or restaurants"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                  <button aria-label="Find">
                    <ArrowRight />
                  </button>
                </form>
                <h2 className="my-5">
                  {busy
                    ? "Loading…"
                    : restaurants.length + " restaurants in " + profile.city}
                </h2>
                {!busy && !restaurants.length && (
                  <p>Try a different dish or check your profile filters.</p>
                )}
                {restaurants.map((r) => (
                  <details className="restaurant" key={r.restaurant_id}>
                    <summary>
                      <div>
                        <h3>{r.name}</h3>
                        <p>
                          {r.cuisine} · {r.dishes.length} matches
                        </p>
                      </div>
                      <span>
                        <Star size={15} />
                        {r.rating}
                      </span>
                      <ChevronDown size={18} />
                    </summary>
                    {r.dishes.map((d) => (
                      <div key={d.dish_id} className="row item">
                        <div>
                          <b>
                            {d.name} · {currency(d.price)}
                          </b>
                          <p>
                            {d.veg_type} · {d.eta_minutes} min · Spice{" "}
                            {d.spice_level}/5
                          </p>
                          {d.allergens.length > 0 && (
                            <p>Contains {d.allergens.join(", ")}</p>
                          )}
                        </div>
                        <button
                          className="signin"
                          onClick={() => change(d, 1, true)}
                        >
                          <Plus size={15} />
                          Add
                        </button>
                      </div>
                    ))}
                  </details>
                ))}
              </>
            )}
          </section>
          <aside>{cartPanel}</aside>
        </div>
      </main>
      <dialog ref={dialog} onCancel={() => setPanel("")}>
        <button
          aria-label="Close"
          className="close"
          onClick={() => setPanel("")}
        >
          <X size={20} />
        </button>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {panel === "join" ? (
          <div className="account">
            <h2>Join group order</h2>
            <p>Pick a dish for the host’s cart. Only the host can review and place the order.</p>
            <button className="small" onClick={()=>open("profile")}>Edit preferences · {diets[profile.diet]} · {profile.allergens.join(", ") || "No listed allergies"}</button>
            <button disabled={busy} className="primary" onClick={()=>groupMenu()}>{shared ? "Refresh menu" : "See eligible dishes"}</button>
            {notice && <p role="status">{notice}</p>}
            {shared && <>
              <strong>{shared.restaurant} · {shared.city} · Group total {currency(shared.total)}</strong>
              {!shared.dishes.length && <p>No dishes fit both profiles and the remaining budget.</p>}
              {shared.dishes.map(d=><div className="row item" key={d.dish_id}>
                <div><b>{d.name}</b><p>{currency(d.price)} · {d.veg_type}</p>
                  {d.allergens.length>0 && <p>Contains {d.allergens.join(", ")}</p>}</div>
                <button className="signin" disabled={busy} onClick={()=>groupMenu(d)}>Add</button>
              </div>)}
            </>}
            <button className="small" onClick={()=>{history.replaceState(null,"",location.pathname);setJoin("");setShared(undefined);setPanel("");setNotice("");}}>Leave invitation</button>
          </div>
        ) : panel === "cart"
          ? cartPanel
          : panel && (
              <form className="account" key={panel} onSubmit={account}>
                <h2>
                  {panel === "profile"
                    ? "Food preferences"
                    : panel === "signup"
                      ? "Create account"
                      : "Welcome back"}
                </h2>
                {panel !== "profile" && (
                  <>
                    <label>
                      Email
                      <input name="email" type="email" required />
                    </label>
                    <label>
                      Password
                      <input
                        name="password"
                        type="password"
                        minLength={10}
                        required
                        placeholder="At least 10 characters"
                      />
                    </label>
                  </>
                )}
                {panel !== "login" && (
                  <>
                    <label>
                      City
                      <select
                        value={draft.city}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            city: e.target.value,
                            lat: undefined,
                            lng: undefined,
                          })
                        }
                      >
                        {cities.map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Address
                      <input
                        maxLength={300}
                        value={draft.address}
                        onChange={(e) =>
                          setDraft({ ...draft, address: e.target.value })
                        }
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-3">
                      <label>
                        Diet
                        <select
                          value={draft.diet}
                          onChange={(e) =>
                            setDraft({ ...draft, diet: e.target.value })
                          }
                        >
                          {Object.entries(diets).map(([k, v]) => (
                            <option key={k} value={k}>
                              {v}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Budget (₹)
                        <input
                          required
                          type="number"
                          min="1"
                          max="1000000"
                          value={draft.budget || ""}
                          onChange={(e) =>
                            setDraft({ ...draft, budget: +e.target.value })
                          }
                        />
                      </label>
                    </div>
                    <fieldset>
                      <legend>Allergens to exclude</legend>
                      {allergens.map((a) => (
                        <label key={a}>
                          <input
                            type="checkbox"
                            checked={draft.allergens.includes(a)}
                            onChange={(e) =>
                              setDraft({
                                ...draft,
                                allergens: e.target.checked
                                  ? [...draft.allergens, a]
                                  : draft.allergens.filter((v) => v !== a),
                              })
                            }
                          />
                          {a.replace("_", " ")}
                        </label>
                      ))}
                    </fieldset>
                  </>
                )}
                <button className="primary" disabled={busy}>
                  {panel === "profile"
                    ? "Save preferences"
                    : panel === "signup"
                      ? "Create account"
                      : "Sign in"}
                </button>
                {panel !== "profile" && (
                  <button
                    type="button"
                    onClick={() => open(panel === "login" ? "signup" : "login")}
                  >
                    {panel === "login"
                      ? "New here? Create account"
                      : "Already registered? Sign in"}
                  </button>
                )}
              </form>
            )}
      </dialog>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
