# Run by starter_kit when the Path of the Fire Wizard node is unlocked. Fire spells cost Fire Stones.
function runemind:starter_kit/wizard_gear
give @s wizards:wand_fire
give @s runes:fire_stone 16
give @s spell_engine:spell_book[spell_engine:spell_container={pool:"wizards:spell_book/fire"},minecraft:item_model="wizards:spell_book/fire",minecraft:custom_name={text:"Fire Manual",italic:false}]
tellraw @s {text:"Hold your Fire Wand and use the key shown on the spell hotbar to cast Fireball. Each cast uses a Fire Stone."}
tellraw @s {text:"Fire Manual: Take this to a Spell Binding Table to learn more Fire spells. Look for one in a village gazebo."}
