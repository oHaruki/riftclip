"""The supported games. League and Tarkov have their own modules, most of the others have a tracker that knows when a match runs,
the rest is recorded as long as it is open."""

# id: (name, programs in lower case); the id is also the name of the switch in the settings
OTHERS = {
    "cs2": ("Counter-Strike 2", ("cs2.exe",)),
    "valorant": ("Valorant", ("valorant-win64-shipping.exe",)),
    "fortnite": ("Fortnite", ("fortniteclient-win64-shipping.exe",)),
    "dota2": ("Dota 2", ("dota2.exe",)),
    "deadlock": ("Deadlock", ("deadlock.exe", "project8.exe")),
    "rocketleague": ("Rocket League", ("rocketleague.exe",)),
    "siege": ("Rainbow Six Siege", ("rainbowsix.exe", "rainbowsix_dx11.exe", "rainbowsix_vulkan.exe")),
    "pubg": ("PUBG: Battlegrounds", ("tslgame.exe",)),
    "wow": ("World of Warcraft", ("wow.exe", "wowclassic.exe")),
    "hearthstone": ("Hearthstone", ("hearthstone.exe",)),
    "starcraft2": ("StarCraft II", ("sc2_x64.exe", "sc2.exe")),
    "warthunder": ("War Thunder", ("aces.exe",)),
    "tanks": ("World of Tanks", ("worldoftanks.exe",)),
    "warships": ("World of Warships", ("worldofwarships64.exe", "worldofwarships.exe")),
    "roblox": ("Roblox", ("robloxplayerbeta.exe",)),
    "apex": ("Apex Legends", ("r5apex.exe", "r5apex_dx12.exe")),
    "overwatch": ("Overwatch", ("overwatch.exe",)),
    "rivals": ("Marvel Rivals", ("marvel-win64-shipping.exe",)),
}
NAMES = {"lol": "League of Legends", "tarkov": "Escape from Tarkov", **{k: name for k, (name, _) in OTHERS.items()}}
