# Run by starter_kit when the Path of the Frost Wizard node is unlocked. Frost spells cost Frost Stones.
function runemind:starter_kit/wizard_gear
give @s wizards:wand_frost
give @s runes:frost_stone 16
give @s spell_engine:spell_book[spell_engine:spell_container={pool:"wizards:spell_book/frost"},minecraft:item_model="wizards:spell_book/frost",minecraft:custom_name={text:"Frost Manual",italic:false}]
tellraw @s {text:"Hold your Frost Wand and use the key shown on the spell hotbar to cast Frost Shard. Each cast uses a Frost Stone."}
tellraw @s {text:"Frost Manual: Take this to a Spell Binding Table to learn more Frost spells. Look for one in a village gazebo."}
