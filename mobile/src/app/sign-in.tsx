import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';

import { ExternalIcon } from '@/components/icons';
import { goBack, StackHeader, useBottomSpace } from '@/components/screen';
import { Button, Field, Notice, Segmented, Sheet, TextLink, Txt } from '@/components/ui';
import { isApiError, PASSWORD_MAX_CHARS, PASSWORD_MIN_CHARS } from '@/lib/api';
import { toArabicDigits } from '@/lib/arabic';
import { api } from '@/lib/client';
import { PRIVACY_URL } from '@/lib/gallery';
import { openExternal } from '@/lib/open-external';
import { colors, layout } from '@/theme/tokens';

type Mode = 'signIn' | 'signUp';

const MODES = [
  { value: 'signIn', label: 'دخول' },
  { value: 'signUp', label: 'حساب جديد' },
] as const;

type Message = { text: string; problem: boolean };

/** Email and password only: sign in, create an account, or ask for a password link. */
export default function SignInScreen() {
  const bottom = useBottomSpace(20);
  const [mode, setMode] = useState<Mode>('signIn');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState<'submit' | 'recover' | null>(null);
  const [message, setMessage] = useState<Message | null>(null);

  // A message answers what was last submitted; it goes away on the next edit.
  const edit = (set: (value: string) => void) => (value: string) => {
    set(value);
    setMessage(null);
  };

  const fail = (error: unknown, fallback: string) => {
    setMessage({ text: isApiError(error) ? error.message : fallback, problem: true });
  };

  const onSubmit = async () => {
    if (busy) return;
    setMessage(null);
    setBusy('submit');
    try {
      if (mode === 'signIn') {
        await api.signIn(email, password);
        goBack();
        return;
      }
      const result = await api.signUp(email, password, name);
      if (result.confirmationPending) {
        setMode('signIn');
        setPassword('');
        setMessage({
          text: 'أرسلنا رابط تأكيد على بريدك. افتحه، ثم ارجع وادخل من هنا.',
          problem: false,
        });
      } else {
        goBack();
      }
    } catch (error) {
      fail(error, mode === 'signIn' ? 'ما قدرنا ندخّلك. حاول مرة ثانية.' : 'ما انعمل الحساب. حاول مرة ثانية.');
    } finally {
      setBusy(null);
    }
  };

  const onRecover = async () => {
    if (busy) return;
    setMessage(null);
    setBusy('recover');
    try {
      await api.recover(email);
      setMessage({
        text: 'إذا البريد مسجّل عندنا، يوصلك عليه رابط تغيّر منه كلمة المرور.',
        problem: false,
      });
    } catch (error) {
      fail(error, 'ما قدرنا نرسل الرابط. حاول مرة ثانية.');
    } finally {
      setBusy(null);
    }
  };

  const signUp = mode === 'signUp';

  return (
    <View style={styles.screen}>
      <ScrollView
        bounces={false}
        overScrollMode="never"
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets
        showsVerticalScrollIndicator={false}
        contentContainerStyle={styles.scroll}>
        <View style={styles.band}>
          <StackHeader title={signUp ? 'حساب جديد' : 'الدخول'} />
          <View style={styles.modes}>
            <Segmented
              accessibilityLabel="دخول أو حساب جديد"
              options={MODES}
              value={mode}
              onChange={(next) => {
                setMode(next);
                setMessage(null);
              }}
            />
          </View>
        </View>

        <Sheet style={[styles.sheet, { paddingBottom: bottom }]}>
          <Txt accessibilityRole="header" variant="sheetTitle">
            {signUp ? 'اعمل حسابك بالبريد وكلمة مرور' : 'ادخل ببريدك وكلمة المرور'}
          </Txt>

          {signUp ? (
            <Field
              label="الاسم (اختياري)"
              value={name}
              onChangeText={edit(setName)}
              autoComplete="name"
              textContentType="name"
              returnKeyType="next"
              maxLength={120}
            />
          ) : null}
          <Field
            label="البريد الإلكتروني"
            latin
            value={email}
            onChangeText={edit(setEmail)}
            keyboardType="email-address"
            inputMode="email"
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="email"
            textContentType="emailAddress"
            returnKeyType="next"
            maxLength={254}
          />
          <Field
            label={
              signUp
                ? `كلمة المرور (${toArabicDigits(PASSWORD_MIN_CHARS)} أحرف أو أكثر)`
                : 'كلمة المرور'
            }
            latin
            value={password}
            onChangeText={edit(setPassword)}
            secureTextEntry
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete={signUp ? 'new-password' : 'current-password'}
            textContentType={signUp ? 'newPassword' : 'password'}
            returnKeyType="go"
            onSubmitEditing={onSubmit}
            maxLength={PASSWORD_MAX_CHARS}
          />

          {message ? <Notice kind={message.problem ? 'problem' : 'info'}>{message.text}</Notice> : null}

          <Button
            label={
              signUp
                ? busy === 'submit'
                  ? 'نعمل حسابك…'
                  : 'أنشئ الحساب'
                : busy === 'submit'
                  ? 'ندخّلك…'
                  : 'ادخل'
            }
            busy={busy === 'submit'}
            disabled={busy === 'recover'}
            onPress={onSubmit}
            style={styles.submit}
          />

          {signUp ? (
            <TextLink
              label="سياسة الخصوصية"
              icon={<ExternalIcon size={14} color={colors.muted} />}
              accessibilityHint="تفتح في المتصفح"
              onPress={() => void openExternal(PRIVACY_URL)}
            />
          ) : (
            <TextLink
              label={busy === 'recover' ? 'نرسل الرابط…' : 'نسيت كلمة المرور؟'}
              accessibilityHint="يرسل رابطاً على البريد المكتوب فوق"
              onPress={onRecover}
            />
          )}
        </Sheet>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.surface },
  scroll: { flexGrow: 1 },
  band: { backgroundColor: colors.ink, paddingBottom: layout.sheetOverlap + 20 },
  modes: { paddingHorizontal: layout.gutter, marginTop: 20 },
  sheet: { flexGrow: 1, gap: 14 },
  submit: { marginTop: 4 },
});
