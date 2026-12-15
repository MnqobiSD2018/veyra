export const isEmail = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim());
/** Zimbabwean mobile numbers: 07X XXX XXXX or +263 7X XXX XXXX. */
export const isZimPhone = (v: string) => /^(?:\+?263|0)7[1378]\d{7}$/.test(v.replace(/[\s()-]/g, ''));
/** Zimbabwean mobile, or any international number written with its country code (+44 7700 900123). */
export const isPhone = (v: string) => isZimPhone(v) || /^\+[1-9]\d{7,14}$/.test(v.replace(/[\s().-]/g, ''));
