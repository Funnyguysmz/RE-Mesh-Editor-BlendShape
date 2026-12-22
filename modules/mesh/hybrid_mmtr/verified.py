"""SHA256 of previously validated mixed-layout RE4 templates."""
# Single INDEX input: the fourth byte alone discriminates packed rows.
FOUR_SOURCE = "6532fbea29abc3bf8274d7eedebe3d8de7365dc296daafef560c2d7b96964508"
FOUR_PACKED = "cc0b94022c746b0996d7ce8a300953bf497ac03fa69bcc5d66c24323482f422c"
FOUR_TEMPLATES = {
    FOUR_SOURCE: FOUR_PACKED,
    # Env_Default_Emissive
    "04613e92050d252a1ccc031fa2bde4219bd753649758e9c6833b61dd53c49524": "91e56da8562c0648b7c6b37685cb8957c108184331c0b139190cdd0793bf790f",
    # GF2_hair
    "bb3bf918ea3d419642a51a70f2aeb9adc7aaa1a18f9f33ed6767c3118c76183c": "a50680d843bd5fa009047a71025cae4f7e0280375bad0b9f55ce963f7e56a540",
    # LocalVeil
    "ba3face9d0f8f6bfa7c3b4bb744c44ecc743e0957b436fe119bfd19727de0a29": "e4a71ca604f9cfa27c828136e7ed52d3d84d9f966ecd3891aba34c9085b4ebd0",
    # LocalHair
    "3a8432b5a9029ada6ec329f75a01ee2003e7453658c378a265502ca9ed49f43d": "6f950235ec10cffbcdea2a1c1314c3b1cfdef66035e29011d67f1a4f5221022d",
}
FOUR_DIGESTS = frozenset(FOUR_TEMPLATES) | frozenset(FOUR_TEMPLATES.values())
KNOWN = {
    *FOUR_TEMPLATES.values(),
    "a3ae91454c14f0886cd8988c84070bf9586240f61fc48a16122bd55a5f87ed24",
    "3a413b53a3daf3ca49cb1c0085daaeceb2ed8c4a6d32c00ffc1e627f07a0e0e6",
    "7e0a5ad6a223fcf374f2d3cdccc56151d279bd73c25fe9e1ff216806a95fa7ea",
    "0c5762f8e93141150ce77915d3fa5201feb72795d4bbf66eb7d6368dfe9d2469",
}
