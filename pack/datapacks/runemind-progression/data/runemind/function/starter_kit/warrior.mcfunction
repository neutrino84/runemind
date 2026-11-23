# Run by starter_kit when the Path of the Warrior node is unlocked.
give @s rogues:warrior_armor_head
give @s rogues:warrior_armor_chest
give @s rogues:warrior_armor_legs
give @s rogues:warrior_armor_feet
give @s rogues:iron_double_axe
give @s spell_engine:spell_book[spell_engine:spell_container={pool:"rogues:spell_book/warrior"},minecraft:item_model="rogues:spell_book/warrior",minecraft:custom_name={text:"Warrior Manual",italic:false}]
tellraw @s {text:"Warrior Manual: Take this to a Spell Binding Table to learn Warrior spells. Look for one in a village gazebo."}
