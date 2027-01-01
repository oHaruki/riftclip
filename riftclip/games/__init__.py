"""The supported games. League and Tarkov have their own modules, some of the others have a tracker that knows when a match runs,
the rest is recorded as long as it is open."""

# id: (name, programs in lower case); the id is also the name of the switch in the settings
OTHERS = {
    "cs2": ("Counter-Strike 2", ("cs2.exe",)),
    "valorant": ("Valorant", ("valorant-win64-shipping.exe",)),
    "fortnite": ("Fortnite", ("fortniteclient-win64-shipping.exe",)),
    "apex": ("Apex Legends", ("r5apex.exe", "r5apex_dx12.exe")),
    "overwatch": ("Overwatch", ("overwatch.exe",)),
    "rocketleague": ("Rocket League", ("rocketleague.exe",)),
    "siege": ("Rainbow Six Siege", ("rainbowsix.exe", "rainbowsix_dx11.exe", "rainbowsix_vulkan.exe")),
    "rivals": ("Marvel Rivals", ("marvel-win64-shipping.exe",)),
}
NAMES = {"lol": "League of Legends", "tarkov": "Escape from Tarkov", **{k: name for k, (name, _) in OTHERS.items()}}
