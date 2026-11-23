# Rewarded once per player by the starter_kit advancement. Its criteria are joined by OR, so only the first class root unlocked is ever granted and a respec cannot claim a second kit.
execute if entity @s[advancements={runemind:starter_kit={archer=true}}] run function runemind:starter_kit/archer
execute if entity @s[advancements={runemind:starter_kit={arcane=true}}] run function runemind:starter_kit/arcane
execute if entity @s[advancements={runemind:starter_kit={fire=true}}] run function runemind:starter_kit/fire
execute if entity @s[advancements={runemind:starter_kit={frost=true}}] run function runemind:starter_kit/frost
execute if entity @s[advancements={runemind:starter_kit={paladin=true}}] run function runemind:starter_kit/paladin
execute if entity @s[advancements={runemind:starter_kit={priest=true}}] run function runemind:starter_kit/priest
execute if entity @s[advancements={runemind:starter_kit={rogue=true}}] run function runemind:starter_kit/rogue
execute if entity @s[advancements={runemind:starter_kit={warrior=true}}] run function runemind:starter_kit/warrior
give @s minecraft:bread 6
give @s minecraft:torch 8
give @s minecraft:copper_pickaxe
