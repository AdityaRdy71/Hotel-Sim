import sys
from client import HotelClient

api = HotelClient()
cmd = sys.argv[1]

if cmd == "rooms":
    for r in api.get_rooms().get("rooms", []):
        print(r)
elif cmd == "bookings":
    for b in api.get_bookings().get("bookings", []):
        print(b)
elif cmd == "assign":
    print(api.assign(sys.argv[2], int(sys.argv[3])))
elif cmd == "clean":
    print(api.clean(int(sys.argv[2])))
elif cmd == "repair":
    print(api.repair(int(sys.argv[2])))
elif cmd == "block":
    with open("blocked_rooms.txt", "a") as f:
        for rm in sys.argv[2:]:
            f.write(f"{rm}\n")
    print("Blocked:", sys.argv[2:])
elif cmd == "unblock":
    open("blocked_rooms.txt", "w").close()
    print("Cleared blocked_rooms.txt")
        