import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';

import { ExternalIcon } from '@/components/icons';
import { TitledScreen } from '@/components/screen';
import { SignInInvite } from '@/components/sign-in-invite';
import { Button, Field, Notice, TextLink, Txt } from '@/components/ui';
import { isApiError } from '@/lib/api';
import { api } from '@/lib/client';
import { PRIVACY_URL } from '@/lib/gallery';
import { openExternal } from '@/lib/open-external';
import { useSession } from '@/lib/session';
import { colors, layout } from '@/theme/tokens';

/** What the person types to confirm deleting the account. */
const DELETE_PHRASE = 'احذف حسابي';

function matchesDeletePhrase(typed: string): boolean {
  return typed.trim().replace(/\s+/g, ' ') === DELETE_PHRASE;
}

export default function AccountScreen() {
  const { status, user } = useSession();
  return (
    <TitledScreen title="الحساب">
      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets
        showsVerticalScrollIndicator={false}>
        {status === 'signedIn' ? <SignedIn email={user?.email ?? null} /> : null}
        {status === 'signedOut' ? (
          <SignInInvite
            title="ادخل لحسابك"
            text="بحسابك تصمّم مبانيك، وتنحفظ مشاريعك وتلقاها في أي جهاز."
          />
        ) : null}
        {status === 'loading' ? null : (
          <TextLink
            label="سياسة الخصوصية"
            icon={<ExternalIcon size={14} color={colors.muted} />}
            accessibilityHint="تفتح في المتصفح"
            onPress={() => void openExternal(PRIVACY_URL)}
            style={styles.privacy}
          />
        )}
      </ScrollView>
    </TitledScreen>
  );
}

function SignedIn({ email }: { email: string | null }) {
  const [signingOut, setSigningOut] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [typed, setTyped] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const onSignOut = async () => {
    setProblem(null);
    setSigningOut(true);
    // The session on this device is cleared even if the server cannot be reached.
    await api.signOut().catch(() => {});
    setSigningOut(false);
  };

  const onDelete = async () => {
    if (!matchesDeletePhrase(typed)) return;
    setProblem(null);
    setDeleting(true);
    try {
      await api.deleteAccount();
    } catch (error) {
      setProblem(isApiError(error) ? error.message : 'ما انحذف الحساب. حاول مرة ثانية.');
      setDeleting(false);
    }
  };

  return (
    <View style={styles.sections}>
      <View style={styles.identity}>
        <Txt variant="label" color={colors.muted}>
          البريد الإلكتروني
        </Txt>
        <Txt variant="rowTitle" selectable>
          {email ?? 'غير معروف'}
        </Txt>
      </View>

      <Button
        label={signingOut ? 'نسجّل خروجك…' : 'سجّل الخروج'}
        variant="secondary"
        busy={signingOut}
        disabled={deleting}
        onPress={onSignOut}
      />

      <View style={styles.divider} />

      <View style={styles.danger}>
        <Txt accessibilityRole="header" variant="sheetTitle">
          حذف الحساب
        </Txt>
        <Txt variant="secondary" color={colors.muted}>
          الحذف يشيل حسابك ومشاريعك كلها نهائياً، وما ترجع بعده.
        </Txt>

        {confirming ? (
          <>
            <Field
              label={`للتأكيد اكتب: ${DELETE_PHRASE}`}
              value={typed}
              onChangeText={setTyped}
              autoCapitalize="none"
              autoCorrect={false}
              editable={!deleting}
            />
            {problem ? <Notice kind="problem">{problem}</Notice> : null}
            <Button
              label={deleting ? 'نحذف الحساب…' : 'احذف الحساب نهائياً'}
              busy={deleting}
              disabled={!matchesDeletePhrase(typed)}
              onPress={onDelete}
            />
            <Button
              label="تراجع"
              variant="secondary"
              disabled={deleting}
              onPress={() => {
                setConfirming(false);
                setTyped('');
                setProblem(null);
              }}
            />
          </>
        ) : (
          <Button label="احذف حسابي" variant="secondary" disabled={signingOut} onPress={() => setConfirming(true)} />
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  scroll: { flex: 1, marginHorizontal: -layout.gutter },
  content: { flexGrow: 1, paddingHorizontal: layout.gutter, paddingBottom: 20 },
  sections: { gap: 14 },
  identity: { gap: 4 },
  divider: { height: 1, backgroundColor: colors.hairline, marginVertical: 6 },
  danger: { gap: 12 },
  privacy: { marginTop: 'auto', paddingTop: 12 },
});
