# Rewarded once per player by the archer_starter_kit advancement, when the Path of the Archer node is unlocked.
give @s archers:archer_armor_head
give @s archers:archer_armor_chest
give @s archers:archer_armor_legs
give @s archers:archer_armor_feet
give @s spell_engine:spell_book[spell_engine:spell_container={pool:"archers:spell_book/archer"},minecraft:item_model="archers:spell_book/archer",minecraft:item_name={translate:"item.archers.spell_book/archer"}]
give @s minecraft:bow[minecraft:custom_name={text:"Apprentice Bow",italic:false},spell_engine:spell_container={access:"ARCHERY",spell_ids:["archers:entangling_roots"]}]
give @s minecraft:arrow 32
tellraw @s {text:"Hold your Apprentice Bow and use the key shown on the spell hotbar to cast Entangling Roots near enemies."}
