import sys

from pio_bus import bus
from pio_bus import pio8255 as ppa

# 8255Bus port assignment:
# A0 bits 1...0 - 10...9   pull-up 
# A1 bits 7...2 - 16...11  pull-up
# A2            - 25...17  pull-up
# B0            - 33...26
# B1            - 36, 35, 8...3
# C0 bit  5     - 39       pull-up
# C1 bit  0     - 1
# C1 bit  1     - 2
# C1 bit  2     - 34
# C1 bits 7, 6, 4, 3 - 41, 40, 38, 37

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
        pio.write(ppa.MODE, [mode0, mode0, mode1])
        self.dir_c = ppa.IN

    def wrAB(self, data):
        self.pio.write(ppa.PORTB, data)

    def wrC(self, data):
        self.pio.write(ppa.PORTA, [data, data])

    def rdC(self):
        # We have to split C into two parts because mode 3 needs
        # different direction for each part
        data = self.pio.read(ppa.PORTA, 2)
        return (data[0] & 0x03) | (data[1] & 0xFC)

    def rdD(self):
        return self.pio.readByte(ppa.PORTA + 2) 

    def ctl(self, data):
        self.ctl_data = data
        data = data|VP1_034_M1.RC
        # We have to split control lines into two parts because mode 3 needs
        # different direction for pin 39 as /RPLY
        self.pio.write(ppa.PORTC, [data, data])

    def doTestAB(self, in_idx, data):
        ok = True
        ab_data = [0, 0]
        # Other input will always be set to a complemenе of 'data', so any ORing
        # (which would happen if selection logic fails) will produce invalid value
        ab_data[in_idx] = data
        ab_data[in_idx ^ 1] = data ^ 0xFF
        self.wrAB(ab_data)
        ch = chr(0x41 + in_idx)
        ok = self.checkWithCOM(0, data, "%s->C transfer" % (ch))
        self.progress(ok)

    # Quick hack
    def rdOut(self, out_port):
        return self.rdD() if out_port == 1 else self.rdC()

    def checkWithCOM(self, out_port, data, stage):
        ok = True
        readback = self.rdOut(out_port)
        if readback != data:
            self.reportError("%s, expected 0x%02X, read 0x%02X (straight)" % (stage, data, readback))
            ok = False
        self.ctl(self.ctl_data ^ VP1_034_M1.COM)
        readback = self.rdOut(out_port)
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
        self.checkWithCOM(1, 0xFF, "C->D output disabled")

    def doTest(self, data):
        self.wrC(data)
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCB|VP1_034_M1.nCA)
        self.ctl(VP1_034_M1.nR|VP1_034_M1.nCB|VP1_034_M1.nST|VP1_034_M1.nCA)
        ok = self.checkWithCOM(1, data, "C->D transfer")
        self.progress(ok)

    def testResetD(self):
        # Reset the data register
        self.ctl(self.ctl_data ^ VP1_034_M1.nR)
        self.ctl(self.ctl_data ^ VP1_034_M1.nR)
        self.checkWithCOM(1, 0xFF, "D reset")


class VP1_034_M2(TestBase):
    RC   = 0x01 # Bits swapped
    C    = (1 << 6)
    nDME = (1 << 2)

    def __init__(self, pio):
        TestBase.__init__(self, "Mode 2")
        self.pio = pio
        mode = ppa.IOMODE(0, 0, ppa.IN, ppa.OUT, ppa.OUT, ppa.OUT)
        pio.write(ppa.MODE, [mode, mode, mode])

    def rdOut(self):
        # We have to split our output into two parts because
        # mode 3 needs different direction for each part
        data = self.pio.read(ppa.PORTA, 3)
        return (data[0] & 0x03) | (data[1] & 0xFC) | (data[2] << 8)

    def ctl(self, data):
        data = data|VP1_034_M2.RC
        # We have to split control lines into two parts because mode 3 needs
        # different direction for pin 39 as /RPLY
        self.pio.write(ppa.PORTC, [data, data])

    def preTest(self):
        # Raise /DME and clear data register
        self.ctl(VP1_034_M2.nDME)
        self.pio.writeWord(ppa.PORTB, 0)
        self.ctl(VP1_034_M2.nDME|VP1_034_M2.C)
        self.ctl(VP1_034_M2.nDME)
        readback = self.rdOut()
        if readback != 0xFFFF:
            self.reportError("output disabled, expected 0xFFFF, read 0x%04X" % (readback))

    def doTest(self, data):
        # Lower /DME and store the data
        self.pio.writeWord(ppa.PORTB, data)
        self.ctl(VP1_034_M2.C)
        self.ctl(0)
        readback = self.rdOut()
        if readback == data:
            self.progress(True)
        else:
            self.reportError("Transfer: expected 0x%04X, read 0x%04X" % (data, readback))


class VP1_034_M3(TestBase):
    # ctl bits
    RC    = 0x03
    nIAKI = (1 << 2)
    nVIRI = (1 << 3)
    nDIN  = (1 << 4)
    nSYNC = (1 << 7)

    # out bits
    nSB   = (1 << 0)
    nVIRQ = (1 << 1)
    nRPLY = (1 << 5)


    def __init__(self, pio, ad_mode, desc):
        TestBase.__init__(self, desc)
        self.pio = pio
        mode0 = ppa.IOMODE(0, 0, ppa.IN, ppa.OUT, ppa.IN, ppa.IN)
        mode1 = ppa.IOMODE(0, 0, ad_mode, ppa.OUT, ppa.OUT, ppa.OUT)
        pio.write(ppa.MODE, [mode0, mode1, mode1])
        self.ctl(VP1_034_M3.nIAKI|VP1_034_M3.nVIRI|VP1_034_M3.nDIN|VP1_034_M3.nSYNC)

    def wrS(self, addr, vec):
        addr = addr >> 3
        vec = vec >> 2
        data = [0, 0]
        data[0] = addr & 0x00FF
        data[1] = vec | ((addr & 0x0300) >> 2)
        self.pio.write(ppa.PORTB, data)

    def wrAD(self, data, bs):
        self.pio.writeWord(ppa.PORTA + 1, data | (bs << 13))

    def rdAD(self):
        return self.pio.readWord(ppa.PORTA + 1) & 0x0FFC

    def rdOut(self):
        out1 = self.pio.readByte(ppa.PORTA) & (VP1_034_M3.nSB|VP1_034_M3.nVIRQ)
        out2 = self.pio.readByte(ppa.PORTC) & (VP1_034_M3.nRPLY)
        return out1|out2

    def ctl(self, data):
        self.pio.writeByte(ppa.PORTC + 1, data|VP1_034_M3.RC)


class VP1_034_M3_Sel(VP1_034_M3):
    def __init__(self, pio):
        VP1_034_M3.__init__(self, pio, ppa.OUT, "Mode 3 address select")

    def preTest(self):
        return
        
    def setSelAddr(self, a):
        self.wrS(a, 0)
        self.sel_addr = a

    def checkOut(self, ctl_value, expected, phase):
        self.ctl(ctl_value)
        readback = self.rdOut()
        if readback != expected:
            self.reportError("%s /SYNC=0, expected %d, got %d" % (phase, expected, readback))
            return False
        return True

    def checkSB(self, expected, phase):
        ok = True
        # /VIRQ and /RPLY must never be asserted
        expected |= VP1_034_M3.nVIRQ|VP1_034_M3.nRPLY
        if not self.checkOut(VP1_034_M3.nIAKI|VP1_034_M3.nVIRI|VP1_034_M3.nDIN,
                             expected, phase + " /SYNC=0"):
            ok = False
        # Simulate read, /SB must be latched
        self.wrAD(0xFFFF, 1)
        if not self.checkOut(VP1_034_M3.nIAKI|VP1_034_M3.nVIRI,
                             expected, phase + " /DIN=0"):
            ok = False
        if not self.checkOut(VP1_034_M3.nIAKI|VP1_034_M3.nVIRI|VP1_034_M3.nDIN|VP1_034_M3.nSYNC,
                             expected | VP1_034_M3.nSB, phase + " /SYNC=1"):
            ok = False
        return ok

    def doTest(self, data):
        ok = True
        self.wrAD(data, 0)
        expected = 0 if (data & 0x1FF8) == (self.sel_addr & 0x1FF8) else VP1_034_M3.nSB
        if not self.checkSB(expected, "Select target 0x%04X bus 0x%04X /BS=0" % (self.sel_addr, data)):
            ok = False
        self.wrAD(data, 1)
        if not self.checkSB(1, "Select target 0x%04X bus 0x%04X /BS=1" % (self.sel_addr, data)):
            ok = False        
        self.progress(ok)


class VP1_034_M3_Int(VP1_034_M3):
    def __init__(self, pio):
        VP1_034_M3.__init__(self, pio, ppa.IN, "Mode 3 interrupt")
    
    def preTest(self):        
        return

    def checkAD(self, expected_ad, phase):
        readback = self.rdAD()
        ok = readback == expected_ad
        if not ok:
            self.reportError("%s AD expected 0x%04X, got 0x%04X" % (phase, expected_ad, readback))
        return ok

    def checkOut(self, ctl_value, expected_out, expected_ad, phase):
        ok = True
        self.ctl(ctl_value)
        readback = self.rdOut()
        if readback != expected_out:
            self.reportError("%s output expected %d, got %d" % (phase, expected_out, readback))
            ok = False
        if not self.checkAD(expected_ad, phase):
            ok = False
        return True

    def doTest(self, data):
        ok = True
        self.wrS(0, data)
        if not self.checkOut(VP1_034_M3.nIAKI|VP1_034_M3.nDIN|VP1_034_M3.nSYNC,
                             VP1_034_M3.nSB|VP1_034_M3.nRPLY,
                             0x0FFC, "/VIRI asserted"):
            ok = False
        if not self.checkOut(VP1_034_M3.nIAKI|VP1_034_M3.nSYNC,
                             VP1_034_M3.nSB|VP1_034_M3.nRPLY,
                             0x0FFC, "/DIN asserted"):
            ok = False
        self.ctl(VP1_034_M3.nSYNC)
        got_rply = False
        for retry in range(0, 5):
            readback = self.rdOut()
            if readback == VP1_034_M3.nSB:
                got_rply = True
                break
        if not got_rply:
            self.reportError("/IAKI asserted, never got /RPLY")
            ok = False
        if not self.checkAD((data & 0xFC) | 0x0F00, "Vector read"):
            ok = False
        if not self.checkOut(VP1_034_M3.nIAKI|VP1_034_M3.nVIRI|VP1_034_M3.nDIN|VP1_034_M3.nSYNC,
                             VP1_034_M3.nSB|VP1_034_M3.nVIRQ|VP1_034_M3.nRPLY,
                             0x0FFC, "Bus release"):
            ok = False
        self.progress(ok)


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


class VP1_034_M3_Sel_Wrap:
    def __init__(self, inner):
        self.inner = inner
        
    def preTest(self):
        return

    def doTest(self, data):
        self.inner.setSelAddr(data)
        run_all_patterns(self.inner, 13)
        
    def reportResult(self):
        return self.inner.reportResult()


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

obj = VP1_034_M3_Sel_Wrap(VP1_034_M3_Sel(pio))
run_all_patterns(obj, 13)
fails += obj.reportResult()

obj = VP1_034_M3_Int(pio)
run_all_patterns(obj, 8)
fails += obj.reportResult()

if fails == 0:
    print("All tests PASS!")
else:
    print(fails, "tests FAILED!")
