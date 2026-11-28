package runemind.establishedvillagers.hire;

public final class Rank {
    private Rank() {
    }

    public static int fromRoll(int roll) {
        if (roll < 20) return 1; // Novice
        if (roll < 39) return 2; // Apprentice
        if (roll < 89) return 3; // Journeyman
        if (roll < 99) return 4; // Expert
        return 5;                // Master
    }
}
