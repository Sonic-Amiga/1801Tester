import sys

from pio_bus import bus
from pio_bus import pio8255 as ppa

# 8255Bus port assignment:
# A0 - 16...9   pull-up
# A1 - 25...17  pull-up
# B0 - 26...33
# B1 - 3...8, 35, 36
# C1 bit 0 - 1
# C1 bit 1 - 2
# C1 bit 2 - 34
# C1 bits 7...3 - 41...36

devs = bus.find_devices()

if len(devs) == 0:
    print("No USB device found")
    sys.exit(255)

pio = devs[0]

class TestBase:
    def __init__(self, desc):
        self.desc = desc + ':'
        self.ok = True
        self.last_ok = True
        print("Checking", desc, end='')

    def progress(self, ok):
        if ok:
            self.last_ok = True
            print(".", end='', flush=True)

    def reportError(self, msg):
        if self.last_ok:
            print()
        self.last_ok = False
        self.ok = False
        print(msg)

    def reportResult(self):
        if self.ok:
            print("PASS")
            return 0
        else:
            print("FAIL")
            return 1

class VP1_034_M1(TestBase):
    RC  = 0x02 # Bits swapped
    nR  = (1 << 2)
    nCD = (1 << 3)
    nCB = (1 << 4)
    COM = (1 << 5)
    nST = (1 << 6)
    nCA = (1 << 7)

    def __init__(self, pio, dirC, desc):
        TestBase.__init__(self, desc)
        self.pio = pio
        mode0 = ppa.IOMODE(0, 0, dirC, ppa.OUT, ppa.OUT, ppa.OUT)
        mode1 = ppa.IOMODE(0, 0, ppa.IN, ppa.OUT, ppa.OUT, ppa.OUT)
        pio.write(ppa.MODE, [mode0, mode1])
        self.dir_c = ppa.IN

    def wrAB(self, data):
        self.pio.write(ppa.PORTB, data)

    def wrC(self, data):
        self.pio.writeByte(ppa.PORTA, data)

    def rdC(self):
        return self.pio.readByte(ppa.PORTA)

    def dirC(self, dir):
        mode = ppa.IOMODE(0, 0, dir, ppa.OUT, ppa.OUT, ppa.OUT)
        self.pio.writeByte(ppa.MODE, mode)
        self.dir_c = dir

    def rdD(self):
        return self.pio.readByte(ppa.PORTA + 1) 

    def ctl(self, data):
        self.ctl_data = data
        self.pio.writeByte(ppa.PORTC + 1, data|VP1_034_M1.RC)

    def doTestAB(self, in_idx, data):
        ok = True
        ab_data = [0, 0]
        # Other input will always be set to a complemenе of 'data', so any ORing
        # (which would happen if selection logic fails) will produce invalid value
        ab_data[in_idx] = data
        ab_data[in_idx ^ 1] = data ^ 0xFF
        self.wrAB(ab_data)
        ch = chr(0x41 + in_idx)
        ok = self.checkWithCOM(ppa.PORTA, data, "%s->C transfer" % (ch))
        self.progress(ok)

    def checkWithCOM(self, out_port, data, stage):
        ok = True
        readback = self.pio.readByte(out_port)
        if readback != data:
            self.reportError("%s, expected 0x%02X, read 0x%02X (straight)" % (stage, data, readback))
            ok = False
        self.ctl(self.ctl_data ^ VP1_034_M1.COM)
        readback = self.pio.readByte(out_port)
        self.ctl(self.ctl_data ^ VP1_034_M1.COM)
        if readback != data ^ 0xFF:
            self.reportError("%s, expected 0x%02X, read 0x%02X (inverse)" % (stage, data, readback))
            ok = False
        return ok


class VP1_034_M1_A(VP1_034_M1):
    def __init__(self, pio):
        VP1_034_M1.__init__(self, pio, ppa.IN, "Mode 1 A->C")
        
    def preTest(self):
        # Raise /CA, /CB, set A and B to zero
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCD|VP1_034_M1.nCB|VP1_034_M1.nST|VP1_034_M1.nCA)
        self.wrAB([0, 0])
        c = self.rdC()
        if c != 0xFF:
            self.reportError("AB->C both inputs disabled, expected 0xFF, read 0x%02X" % (c))
        # Now activate /CA
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCD|VP1_034_M1.nCB|VP1_034_M1.nST)

    def doTest(self, data):
        self.doTestAB(0, data)

class VP1_034_M1_B(VP1_034_M1):
    def __init__(self, pio):
        VP1_034_M1.__init__(self, pio, ppa.IN, "Mode 1 B->C")
        
    def preTest(self):
        # Activate /CB
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCD|VP1_034_M1.nST|VP1_034_M1.nCA)

    def doTest(self, data):
        self.doTestAB(1, data)

class VP1_034_M1_D(VP1_034_M1):
    def __init__(self, pio):
        VP1_034_M1.__init__(self, pio, ppa.OUT, "Mode 1 C->D")

    def preTest(self):
        # Raise /CA, /CB
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCD|VP1_034_M1.nCB|VP1_034_M1.nST|VP1_034_M1.nCA)
        self.wrC(0)
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCD|VP1_034_M1.nCB|VP1_034_M1.nCA)
        self.checkWithCOM(ppa.PORTA + 1, 0xFF, "C->D output disabled")

    def doTest(self, data):
        self.wrC(data)
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCB|VP1_034_M1.nCA)
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCB|VP1_034_M1.nST|VP1_034_M1.nCA)
        ok = self.checkWithCOM(ppa.PORTA + 1, data, "C->D transfer")
        self.progress(ok)

    def testResetD(self):
        # Reset the data register
        self.ctl(self.ctl_data ^ VP1_034_M1.nR)
        self.ctl(self.ctl_data ^ VP1_034_M1.nR)
        self.checkWithCOM(ppa.PORTA + 1, 0xFF, "D reset")

class VP1_034_M2(TestBase):
    RC   = 0x01 # Bits swapped
    C    = (1 << 6)
    nDME = (1 << 2)

    def __init__(self, pio):
        TestBase.__init__(self, "Mode 2")
        self.pio = pio
        mode = ppa.IOMODE(0, 0, ppa.IN, ppa.OUT, ppa.OUT, ppa.OUT)
        pio.write(ppa.MODE, [mode, mode])

    def ctl(self, data):
        self.pio.writeByte(ppa.PORTC + 1, data|VP1_034_M2.RC)

    def preTest(self):
        # Raise /DME and clear data register
        self.ctl(VP1_034_M2.nDME)
        self.pio.writeWord(ppa.PORTB, 0)
        self.ctl(VP1_034_M2.nDME|VP1_034_M2.C)
        self.ctl(VP1_034_M2.nDME)
        readback = self.pio.readWord(ppa.PORTA)
        if readback != 0xFFFF:
            self.reportError("output disabled, expected 0xFFFF, read 0x%04X" % (readback))

    def doTest(self, data):
        # Lower /DME and store the data
        self.pio.writeWord(ppa.PORTB, data)
        self.ctl(VP1_034_M2.C)
        self.ctl(0)
        readback = self.pio.readWord(ppa.PORTA)
        if readback == data:
            self.progress(True)
        else:
            self.reportError("Transfer: expected 0x%04X, read 0x%04X" % (data, readback))
        return False


def run_test_pattern(data, n, bitwidth, obj):
    mask = (1 << bitwidth) - 1
    for bit in range(0, n):
        data = data & mask
        obj.doTest(data)
        data = data << 1
        carry = (data >> bitwidth) & 1
        data = data | carry


def run_all_patterns(obj, bitwidth):
    obj.preTest()
    run_test_pattern(0x0001, bitwidth, bitwidth, obj)
    run_test_pattern(0xFFFE, bitwidth, bitwidth, obj)
    run_test_pattern(0x5555, 2, bitwidth, obj)


fails = 0
obj = VP1_034_M1_A(pio)
run_all_patterns(obj, 8)
fails += obj.reportResult()

obj = VP1_034_M1_B(pio)
run_all_patterns(obj, 8)
fails += obj.reportResult()

obj = VP1_034_M1_D(pio)
run_all_patterns(obj, 8)
obj.testResetD()
fails += obj.reportResult()

obj = VP1_034_M2(pio)
run_all_patterns(obj, 16)
fails += obj.reportResult()
            
if fails == 0:
    print("All tests PASS!")
else:
    print(fails, "tests FAILED!")
