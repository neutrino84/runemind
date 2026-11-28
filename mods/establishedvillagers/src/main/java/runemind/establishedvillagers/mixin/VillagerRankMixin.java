package runemind.establishedvillagers.mixin;

import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.DifficultyInstance;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.SpawnGroupData;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.entity.npc.villager.VillagerData;
import net.minecraft.world.entity.npc.villager.VillagerProfession;
import net.minecraft.world.level.ServerLevelAccessor;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
import runemind.establishedvillagers.hire.Rank;

@Mixin(Villager.class)
public abstract class VillagerRankMixin {
    @Unique
    private static final String AWAITING_HIRE_KEY = "establishedvillagers:awaiting_hire";

    @Unique
    private boolean establishedvillagers$awaitingHire;

    @Shadow
    private void increaseMerchantCareer(ServerLevel level) {
    }

    @Inject(method = "finalizeSpawn", at = @At("HEAD"))
    private void establishedvillagers$markStructureVillager(
            ServerLevelAccessor level,
            DifficultyInstance difficulty,
            EntitySpawnReason reason,
            SpawnGroupData groupData,
            CallbackInfoReturnable<SpawnGroupData> cir) {
        VillagerData data = ((Villager) (Object) this).getVillagerData();
        this.establishedvillagers$awaitingHire = reason == EntitySpawnReason.STRUCTURE
                && data.profession().is(VillagerProfession.NONE)
                && data.level() == 1;
    }

    @Inject(method = "setVillagerData", at = @At("TAIL"))
    private void establishedvillagers$rollRank(VillagerData data, CallbackInfo ci) {
        Villager self = (Villager) (Object) this;
        if (!this.establishedvillagers$awaitingHire
                || data.profession().is(VillagerProfession.NONE)
                || !(self.level() instanceof ServerLevel level)) {
            return;
        }
        this.establishedvillagers$awaitingHire = false;
        self.getOffers();
        int rank = Rank.fromRoll(self.getRandom().nextInt(100));
        for (int step = 1; step < rank; step++) {
            this.increaseMerchantCareer(level);
        }
        self.setVillagerXp(VillagerData.getMinXpPerLevel(rank));
    }

    @Inject(method = "addAdditionalSaveData", at = @At("TAIL"))
    private void establishedvillagers$saveAwaitingHire(ValueOutput output, CallbackInfo ci) {
        if (this.establishedvillagers$awaitingHire) {
            output.putBoolean(AWAITING_HIRE_KEY, true);
        }
    }

    @Inject(method = "readAdditionalSaveData", at = @At("TAIL"))
    private void establishedvillagers$loadAwaitingHire(ValueInput input, CallbackInfo ci) {
        this.establishedvillagers$awaitingHire = input.getBooleanOr(AWAITING_HIRE_KEY, false);
    }
}
