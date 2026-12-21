"""SHA256 of previously validated mixed-layout RE4 templates."""
# Single INDEX input: the fourth byte alone discriminates packed rows.
FOUR_SOURCE = "6532fbea29abc3bf8274d7eedebe3d8de7365dc296daafef560c2d7b96964508"
FOUR_PACKED = "cc0b94022c746b0996d7ce8a300953bf497ac03fa69bcc5d66c24323482f422c"
KNOWN = {
    FOUR_PACKED,
    "a3ae91454c14f0886cd8988c84070bf9586240f61fc48a16122bd55a5f87ed24",
    "3a413b53a3daf3ca49cb1c0085daaeceb2ed8c4a6d32c00ffc1e627f07a0e0e6",
    "7e0a5ad6a223fcf374f2d3cdccc56151d279bd73c25fe9e1ff216806a95fa7ea",
    "0c5762f8e93141150ce77915d3fa5201feb72795d4bbf66eb7d6368dfe9d2469",
}
