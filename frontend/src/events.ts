// Fetch allows bearer headers and POST bodies without placing tokens in URLs.
export async function events(
  url: string,
  token: string,
  receive: (kind: string, data: any) => void,
  signal?: AbortSignal,
  message?: string,
) {
  const response = await fetch("/api/" + url, {
    signal,
    method: message === undefined ? "GET" : "POST",
    headers: {
      Authorization: "Bearer " + token,
      Accept: "text/event-stream",
      "Content-Type": "application/json",
    },
    body: message === undefined ? undefined : JSON.stringify({ message }),
  });
  if (
    !response.ok ||
    !response.body ||
    !response.headers.get("content-type")?.includes("text/event-stream")
  ) {
    throw Error(
      response.status === 401
        ? "Session expired. Sign in again."
        : "Stream unavailable",
    );
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer = (buffer + value).replace(/\r\n/g, "\n");
      let cut;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const frame = buffer.slice(0, cut).split("\n");
        buffer = buffer.slice(cut + 2);
        const kind = frame
          .find((line) => line.startsWith("event:"))
          ?.slice(6)
          .trim();
        const data = frame
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5))
          .join("\n");
        if (kind && data) receive(kind, JSON.parse(data));
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}

export const labels: Record<string, string> = {
  favourite_dish: "Find a past favourite",
  search_restaurants: "Search eligible restaurants",
  get_menu: "Read menu",
  view_cart: "Check cart",
  add_to_cart: "Add dish",
  update_cart: "Update quantities",
  clear_cart: "Clear cart",
  preview_order: "Validate order",
  place_order: "Submit confirmation",
  track_order: "Check delivery",
  cancel_order: "Cancel order",
};
export const stages: Record<string, string> = {
  PLACED: "Order placed",
  ACCEPTED: "Restaurant accepted your order",
  PREPARING: "Your meal is being prepared",
  OUT_FOR_DELIVERY: "Your order is on the way",
  DELIVERED: "Order delivered",
  CANCELLED: "Order cancelled",
};
