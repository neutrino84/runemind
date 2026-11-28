package runemind.establishedvillagers.hire;

public final class Rank {
    private Rank() {
    }

    public static int fromRoll(int roll) {
        if (roll < 23) return 2; // Apprentice
        if (roll < 83) return 3; // Journeyman
        if (roll < 95) return 4; // Expert
        return 5;                // Master
    }
}
