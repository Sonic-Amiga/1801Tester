all: CPUTester.hex

CPUTester.obj: CPUTester.mac
	macro11 -o $@ $^

CPUTester.bin: CPUTester.obj
	obj2bin.pl --raw --rt11 --memsize 0200000 --outfile $@ $^

CPUTester.rom: CPUTester.bin
	rev16.py -E -x $< -b $@ -c 001

CPUTester.hex: CPUTester.rom CPUTester.cat
	srec_cat @CPUTester.cat

.PHONY: release
release: CPUTester.hex
	cp -vf $@ ../CPUTester_Firmware.hex
	

clean:
	rm -f *.obj *.bin *.rom *.hex
