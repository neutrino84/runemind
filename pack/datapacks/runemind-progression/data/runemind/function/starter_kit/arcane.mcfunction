# Run by starter_kit when the Path of the Arcane Wizard node is unlocked. Arcane spells cost Arcane Stones.
function runemind:starter_kit/wizard_gear
give @s wizards:staff_wizard[spell_engine:spell_container={access:"MAGIC",spell_ids:["wizards:arcane_blast"]},!spell_engine:spell_choice]
give @s runes:arcane_stone 16
give @s spell_engine:spell_book[spell_engine:spell_container={pool:"wizards:spell_book/arcane"},minecraft:item_model="wizards:spell_book/arcane",minecraft:custom_name={text:"Arcane Manual",italic:false}]
tellraw @s {text:"Hold your Wizard Staff and use the key shown on the spell hotbar to cast Arcane Blast. Each cast uses an Arcane Stone."}
tellraw @s {text:"Arcane Manual: Take this to a Spell Binding Table to learn more Arcane spells. Look for one in a village gazebo."}
