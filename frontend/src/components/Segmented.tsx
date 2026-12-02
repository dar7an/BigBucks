import {SegmentedControl, SegmentedControlIndicator, SegmentedControlItem} from '@ui-sdk/react/segmented-control';

type SegmentedProps<T extends string> = {
  label: string;
  value: T;
  onValueChange: (value: T) => void;
  options: {value: T; label: string}[];
  disabled?: boolean;
};

export function Segmented<T extends string>({label, value, onValueChange, options, disabled}: SegmentedProps<T>) {
  return (
    <SegmentedControl
      aria-label={label}
      value={value}
      onValueChange={next => {
        if (next) onValueChange(next as T);
      }}
      disabled={disabled}
    >
      <SegmentedControlIndicator />
      {options.map(option => (
        <SegmentedControlItem key={option.value} value={option.value}>
          {option.label}
        </SegmentedControlItem>
      ))}
    </SegmentedControl>
  );
}
