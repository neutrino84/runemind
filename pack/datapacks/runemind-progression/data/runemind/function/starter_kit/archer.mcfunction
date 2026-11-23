# Granted once when the player first selects the Archer path.
give @s archers:archer_armor_head
give @s archers:archer_armor_chest
give @s archers:archer_armor_legs
give @s archers:archer_armor_feet
give @s minecraft:bow[spell_engine:spell_container={access:"ARCHERY",spell_ids:["archers:entangling_roots"]}]
give @s minecraft:arrow 32
give @s spell_engine:spell_book[spell_engine:spell_container={pool:"archers:spell_book/archer"},minecraft:item_model="archers:spell_book/archer",minecraft:custom_name={text:"Archery Manual",italic:false}]
tellraw @s {text:"Hold your bow and use the key shown on the spell hotbar to cast Entangling Roots."}
tellraw @s {text:"Take your Archery Manual to a Spell Binding Table to learn more archery skills."}
