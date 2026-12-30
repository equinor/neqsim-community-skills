# Thermowell Wake-Frequency Screening

Screening check of the wake-frequency ratio fs / fn of a thermowell (ASME PTC 19.3 TW-2016 style criterion fs / fn at most 0.4) and of how the ratio moves when pressure or flow changes.

```bash
python -m pip install -e skills/process/neqsim-thermowell-wake-frequency
python -m pytest -m ci skills/process/neqsim-thermowell-wake-frequency/tests
```

The beam model is a screening estimate (about +-10 % in the natural frequency). The vendor calculation of the installed thermowell governs; use this skill to see which way a pressure or rate change pushes the ratio, and how much room is left.
