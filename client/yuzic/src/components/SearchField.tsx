import React from 'react';
import { StyleSheet, TextInput, type TextInputProps } from 'react-native';

import { useTheme } from '@/features/theme/useTheme';
import { spacing, typography } from '@/constants/design';

/** The box that narrows the list under it. Takes the width it is given. */
const SearchField: React.FC<{
  value: string;
  onChangeText: TextInputProps['onChangeText'];
  placeholder: string;
}> = ({ value, onChangeText, placeholder }) => {
  const { colors } = useTheme();
  return (
    <TextInput
      value={value}
      onChangeText={onChangeText}
      placeholder={placeholder}
      placeholderTextColor={colors.subtext}
      accessibilityLabel={placeholder}
      autoCorrect={false}
      clearButtonMode="while-editing"
      returnKeyType="search"
      style={[styles.input, { color: colors.text, borderColor: colors.subtext }]}
    />
  );
};

export default SearchField;

const styles = StyleSheet.create({
  input: {
    ...typography.rowSubtitle,
    flex: 1,
    borderWidth: StyleSheet.hairlineWidth,
    borderRadius: spacing.sm,
    padding: spacing.sm,
  },
});
