package com.stephhoang.smartdoc.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.LocalDate

class NamingTest {
    @Test fun batchNameIsZeroPadded() {
        assertEquals("04.11.26", Naming.batchName(LocalDate.of(2026, 11, 4)))
        assertEquals("13.11.26", Naming.batchName(LocalDate.of(2026, 11, 13)))
    }

    @Test fun batchDateReadsOldAndNewNames() {
        val d = LocalDate.of(2026, 11, 4)
        assertEquals(d, Naming.batchDate("04.11.26"))
        assertEquals(d, Naming.batchDate("4.11.26"))
        assertEquals(d, Naming.batchDate("4.11.26am"))
        assertEquals(d, Naming.batchDate("4.11.26PM"))
        assertEquals(d, Naming.batchDate("04.11.2026-2"))
        assertNull(Naming.batchDate("31.02.26"))
        assertNull(Naming.batchDate("Lô thử"))
    }

    @Test fun serialNormalizes() {
        assertEquals(Serial("AB", "123456"), Serial.parse("ab123456"))
        assertEquals(Serial("AB", "12345678"), Serial.parse(" AB-12345678 "))
        assertEquals(Serial("ĐA", "00305474"), Serial.parse("đa 00305474"))
        assertEquals("AB 123456", Serial.parse("AB:123456").toString())
        assertNull(Serial.parse("ABC 123456"))
        assertNull(Serial.parse("AB 12345"))
        assertNull(Serial.parse("AB 123456789"))
    }

    @Test fun fileNameIsCanonical() {
        assertEquals("AB 12345678-GCN.pdf", Naming.fileName(Serial("AB", "12345678"), DocumentKind.GCN))
        assertEquals("A 123456-GT.pdf", Naming.fileName(Serial("A", "123456"), DocumentKind.GT))
    }

    @Test fun sanitizedBatchName() {
        assertEquals("1-2-3", Naming.sanitizedBatchName("1/2:3"))
        assertEquals("lo", Naming.sanitizedBatchName("..lo"))
        assertEquals("lo-chua-dat-ten", Naming.sanitizedBatchName("  "))
    }
}
