# Run by starter_kit when the Path of the Rogue node is unlocked. Two daggers because some Rogue spells use the dual-wield school.
give @s rogues:rogue_armor_head
give @s rogues:rogue_armor_chest
give @s rogues:rogue_armor_legs
give @s rogues:rogue_armor_feet
give @s rogues:iron_dagger 2
give @s spell_engine:spell_book[spell_engine:spell_container={pool:"rogues:spell_book/rogue"},minecraft:item_model="rogues:spell_book/rogue",minecraft:custom_name={text:"Rogue Manual",italic:false}]
tellraw @s {text:"Rogue Manual: Take this to a Spell Binding Table to learn Rogue spells. Look for one in a village gazebo."}
