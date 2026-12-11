import time
import os
from typing import Dict, List, Optional, Set
from client import HotelClient
from ai_brain import parse_comment, handle_message, CommentPrefs

ROOM_RANK = {"single": 1, "double": 2, "family": 3}

def get_blocked_rooms() -> Set[int]:
    if not os.path.exists("blocked_rooms.txt"):
        return set()
    with open("blocked_rooms.txt") as f:
        return {int(line.strip()) for line in f if line.strip().isdigit()}

def pick_best_room(
    booking: dict,
    prefs: CommentPrefs,
    rooms: List[dict],
    reserved_rooms: Set[int],
) -> Optional[int]:
    req_type = booking.get("room_type", "single")
    if prefs.min_room_type and ROOM_RANK.get(prefs.min_room_type, 1) > ROOM_RANK.get(req_type, 1):
        req_type = prefs.min_room_type

    req_rank = ROOM_RANK.get(req_type, 1)
    need_step_free = bool(booking.get("step_free")) or prefs.must_be_step_free

    candidates = []
    for r in rooms:
        r_num = r["room"]
        if r.get("occupied_by") is not None:
            continue
        if not r.get("clean") or r.get("cleaner_inside"):
            continue
        if r_num in reserved_rooms:
            continue

        r_rank = ROOM_RANK.get(r["type"], 1)
        if r_rank < req_rank:
            continue
        if need_step_free and r["floor"] != 1:
            continue
        if prefs.min_floor and r["floor"] < prefs.min_floor:
         continue
        if prefs.max_floor and r["floor"] > prefs.max_floor:
         continue
            
        # Lower score = better match
        score = 0
        score += (r_rank - req_rank) * 10  # Prefer exact room size (save family rooms)
        if prefs.preferred_floor and r["floor"] != prefs.preferred_floor:
            score += 5
        if prefs.avoid_floor and r["floor"] == prefs.avoid_floor:
            score += 8
        if prefs.prefer_high_floor:
            score += (4 - r["floor"]) * 2
        if prefs.prefer_low_floor:
            score += (r["floor"] - 1) * 2
        if booking.get("unknown_type"):
         # Prefer double (0), then family (5), then single (15)
         score = {2: 0, 3: 5, 1: 15}.get(r_rank, 10)

        candidates.append((score, r_num))

    if not candidates:
        return None
    candidates.sort()
    return candidates[0][1]


def run_hotel():
    api = HotelClient()
    bookings: Dict[str, dict] = {}
    prefs_map: Dict[str, CommentPrefs] = {}
    replied_msgs: Set[str] = set()
    active_cleaners: Set[int] = set()
    active_repairs: Set[int] = set()
    repair_queue: List[int] = []
    after_id = 0

    print("🏨 Starting Hotel Bot...")
    init_bookings = api.get_bookings()
    if init_bookings:
        for b in init_bookings.get("bookings", []):
            bid = b["booking_id"]
            bookings[bid] = b
            if b.get("comment"):
                prefs_map[bid] = parse_comment(b["comment"])

    print(f"Loaded {len(bookings)} initial bookings. Entering main loop...")

    while True:
        status_resp = api.get_status()
        if status_resp and status_resp.get("finished"):
            print(f"✅ Day finished at {status_resp.get('hotel_time')}!")
            break

        # 1. Pull all new events
        while True:
            ev_resp = api.get_events(after=after_id)
            if not ev_resp:
                break
            events = ev_resp.get("events", [])
            after_id = ev_resp.get("next", after_id)
            hotel_time = ev_resp.get("hotel_time", "??:??")

            for ev in events:
                etype = ev["type"]
                data = ev.get("data", {})
                print(f"[{hotel_time}] EVENT: {etype} | {data}")

                if etype == "booking.created":
                 bid = data["booking_id"]
                 bookings[bid] = data
                 if data.get("comment") and bid not in prefs_map:
                     prefs_map[bid] = parse_comment(data["comment"])

                elif etype == "booking.changed":
                    bid = data["booking_id"]
                    if bid in bookings:
                        bookings[bid].update(data)
                    else:
                        bookings[bid] = data
                    if "comment" in data:
                        prefs_map[bid] = parse_comment(data.get("comment", ""))

                elif etype == "booking.cancelled":
                    bid = data["booking_id"]
                    if bid in bookings:
                        bookings[bid]["status"] = "cancelled"

                elif etype == "guest.arrived":
                    bid = data["booking_id"]
                    if bid not in bookings or not bookings[bid].get("room_type"):
                        refreshed = api.get_bookings()
                        if refreshed:
                            for rb in refreshed.get("bookings", []):
                                rbid = rb["booking_id"]
                                prev_room = bookings.get(rbid, {}).get("room")
                                bookings[rbid] = rb
                                if prev_room and not bookings[rbid].get("room"):
                                    bookings[rbid]["room"] = prev_room
                                if rb.get("comment") and rbid not in prefs_map:
                                    prefs_map[rbid] = parse_comment(rb["comment"])
                    if bid in bookings:
                     bookings[bid]["status"] = "arrived"
                     if not bookings[bid].get("room_type"):
                         bookings[bid]["unknown_type"] = True
                    else:
                     bookings[bid] = {"booking_id": bid, "room_type": "single", "unknown_type": True, "status": "arrived", "room": None}
                        
                elif etype == "guest.checked_out":
                    bid = data["booking_id"]
                    if bid in bookings:
                        bookings[bid]["status"] = "checked_out"

                elif etype == "cleaning.finished":
                    active_cleaners.discard(data.get("room"))

                elif etype == "repair.finished":
                    active_repairs.discard(data.get("room"))

                elif etype == "message.received":
                    mid = data["message_id"]
                    if mid not in replied_msgs:
                        bid = data.get("booking_id")
                        b_info = bookings.get(bid, {})
                        decision = handle_message(data.get("text", ""), b_info)
                        api.reply(mid, decision.reply_text, decision.topics, decision.escalate)
                        replied_msgs.add(mid)
                        print(f"   ↳ REPLIED ({decision.topics}, escalate={decision.escalate})")
                        if decision.needs_repair:
                         rm = b_info.get("room")
                         if not rm:
                             live_rooms = (api.get_rooms() or {}).get("rooms", [])
                             rm = next((r["room"] for r in live_rooms if r.get("occupied_by") == bid), None)
                         if rm and rm not in repair_queue and rm not in active_repairs:
                             repair_queue.append(rm)
                             print(f"   ↳ QUEUED REPAIR for Room {rm}")

                elif etype == "notice":
                    print("\n" + "!" * 70)
                    print(f"🚨🚨🚨 MID-DAY NOTICE AT {hotel_time} 🚨🚨🚨")
                    print(data.get("text", data))
                    print("!" * 70 + "\n\a")

            if len(events) < 50:
                break

        # 2. Fetch live room state
        rooms_resp = api.get_rooms()
        if not rooms_resp:
            time.sleep(1.5)
            continue
        rooms = rooms_resp.get("rooms", [])

        # Sync active_cleaners with live room state
        active_cleaners = {r["room"] for r in rooms if r.get("cleaner_inside")}

        # 2.5 Self-heal rejected assignments (room too small or needs Floor 1)
        occupied_bids = {r["occupied_by"] for r in rooms if r.get("occupied_by")}
        room_by_num = {r["room"]: r for r in rooms}
        for bid, b in bookings.items():
            if b.get("status") == "arrived" and b.get("room") and bid not in occupied_bids:
                bad_room = b["room"]
                bad_info = room_by_num.get(bad_room, {})
                print(f"   ⚠️ Room {bad_room} rejected for {bid} — retrying!")
                b["room"] = None
                b["unknown_type"] = False
                if bad_info.get("type") == "single":
                    b["room_type"] = "double"
                elif bad_info.get("type") == "double":
                    b["room_type"] = "family"
                else:
                    b["step_free"] = True
                if bad_info.get("type") == "single":
                    b["room_type"] = "double"
                elif bad_info.get("type") == "double":
                    b["room_type"] = "family"
                else:
                    b["step_free"] = True
                    b["room_type"] = "single"
                    b["unknown_type"] = True

        # 3. Assign rooms to arrived guests who don't have a room yet
        reserved = {
            b["room"] for b in bookings.values()
            if b.get("room") and b.get("status") not in ("cancelled", "checked_out")
        } | get_blocked_rooms()
        for bid, b in bookings.items():
            if b.get("status") == "arrived" and not b.get("room"):
                prefs = prefs_map.get(bid, CommentPrefs())
                chosen = pick_best_room(b, prefs, rooms, reserved)
                if chosen:
                    res = api.assign(bid, chosen)
                    if res:
                        b["room"] = chosen
                        reserved.add(chosen)
                        print(f"   ✅ ASSIGNED {b.get('guest', bid)} -> Room {chosen}")
                else:
                    print(f"   ⏳ Waiting for clean suitable room for {bid}...")

        # 4. Dispatch cleaners (max 2 at a time, NEVER into occupied rooms)
        if len(active_cleaners) < 2:
            for r in rooms:
                if len(active_cleaners) >= 2:
                    break
                if not r["clean"] and r["occupied_by"] is None and not r["cleaner_inside"]:
                    res = api.clean(r["room"])
                    if res:
                        active_cleaners.add(r["room"])
                        print(f"   🧹 DISPATCHED CLEANER -> Room {r['room']}")

        # 5. Dispatch repair person (max 1 at a time)
        if len(active_repairs) < 1 and repair_queue:
            rm = repair_queue.pop(0)
            res = api.repair(rm)
            if res:
                active_repairs.add(rm)
                print(f"   🔧 DISPATCHED REPAIR -> Room {rm}")

        time.sleep(1.5)


if __name__ == "__main__":
    run_hotel()

   