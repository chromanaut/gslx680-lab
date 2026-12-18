.set COUNTER_TEST, 1
.ifndef READ_ADDRESS
    .set READ_ADDRESS, 0x500
.endif
.include "word_map_once.s"
