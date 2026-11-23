# Run by starter_kit when the Path of the Arcane Wizard node is unlocked. Arcane spells cost Arcane Stones.
function runemind:starter_kit/wizard_gear
give @s wizards:wand_arcane
give @s runes:arcane_stone 16
give @s spell_engine:spell_book[spell_engine:spell_container={pool:"wizards:spell_book/arcane"},minecraft:item_model="wizards:spell_book/arcane",minecraft:custom_name={text:"Arcane Manual",italic:false}]
tellraw @s {text:"Hold your Arcane Wand and use the key shown on the spell hotbar to cast Arcane Bolt. Each cast uses an Arcane Stone."}
tellraw @s {text:"Arcane Manual: Take this to a Spell Binding Table to learn more Arcane spells. Look for one in a village gazebo."}
