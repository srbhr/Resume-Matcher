'use client';

import React, { useId } from 'react';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/ui/empty-state';
import { Textarea } from '@/components/ui/textarea';
import { Education } from '@/components/dashboard/resume-component';
import { Plus } from '@/components/ui/icons/plus';
import { useTranslations } from '@/lib/i18n';
import { SortableItemList } from '../sortable-item-list';
import { EntryCard, entrySummary } from './entry-card';
import { duplicateById } from '@/lib/utils/reorder-items';

interface EducationFormProps {
  data: Education[];
  onChange: (data: Education[]) => void;
}

export const EducationForm: React.FC<EducationFormProps> = ({ data, onChange }) => {
  const { t } = useTranslations();
  const fieldId = useId();

  const handleAdd = () => {
    const newId = Math.max(...data.map((d) => d.id), 0) + 1;
    onChange([
      ...data,
      {
        id: newId,
        institution: '',
        degree: '',
        years: '',
        description: '',
      },
    ]);
  };

  const handleRemove = (id: number) => {
    onChange(data.filter((item) => item.id !== id));
  };

  const handleChange = (id: number, field: keyof Education, value: string) => {
    onChange(
      data.map((item) => {
        if (item.id === id) {
          return { ...item, [field]: value };
        }
        return item;
      })
    );
  };

  return (
    <div className="space-y-6">
      {data.length === 0 ? (
        <EmptyState
          variant="framed"
          title={t('builder.genericItemForm.noEntries', { label: t('resume.sections.education') })}
          action={
            <Button variant="outline" size="sm" onClick={handleAdd}>
              <Plus aria-hidden="true" />
              {t('builder.forms.education.addFirstSchool')}
            </Button>
          }
        />
      ) : (
        <SortableItemList
          id="education-items"
          items={data}
          onReorder={onChange}
          animateItems
          handleInside
          className="space-y-4"
        >
          {(item, _index, handle) => (
            <EntryCard
              title={item.institution || ''}
              summary={entrySummary(item.degree, item.years)}
              handle={handle}
              onDuplicate={() => onChange(duplicateById(data, item.id))}
              onRemove={() => handleRemove(item.id)}
            >
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor={`${fieldId}-${item.id}-institution`}>
                    {t('builder.forms.education.fields.institution')}
                  </Label>
                  <Input
                    id={`${fieldId}-${item.id}-institution`}
                    value={item.institution || ''}
                    onChange={(e) => handleChange(item.id, 'institution', e.target.value)}
                    placeholder={t('builder.forms.education.placeholders.institution')}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor={`${fieldId}-${item.id}-degree`}>
                    {t('builder.forms.education.fields.degree')}
                  </Label>
                  <Input
                    id={`${fieldId}-${item.id}-degree`}
                    value={item.degree || ''}
                    onChange={(e) => handleChange(item.id, 'degree', e.target.value)}
                    placeholder={t('builder.forms.education.placeholders.degree')}
                  />
                </div>
                <div className="space-y-2">
                  {/* Many people leave degree dates out; say the field may stay empty. */}
                  <Label htmlFor={`${fieldId}-${item.id}-years`}>
                    {t('builder.genericItemForm.fields.years')}{' '}
                    <span className="text-steel">({t('common.optional')})</span>
                  </Label>
                  <Input
                    id={`${fieldId}-${item.id}-years`}
                    value={item.years || ''}
                    onChange={(e) => handleChange(item.id, 'years', e.target.value)}
                    placeholder={t('builder.forms.education.placeholders.years')}
                  />
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor={`${fieldId}-${item.id}-description`}>
                  {t('builder.forms.education.fields.descriptionOptional')}
                </Label>
                <Textarea
                  id={`${fieldId}-${item.id}-description`}
                  value={item.description || ''}
                  onChange={(e) => handleChange(item.id, 'description', e.target.value)}
                  className="min-h-[60px]"
                  placeholder={t('builder.forms.education.placeholders.description')}
                />
              </div>
            </EntryCard>
          )}
        </SortableItemList>
      )}

      {data.length > 0 && (
        <Button variant="outline" size="sm" className="w-full" onClick={handleAdd}>
          <Plus aria-hidden="true" />
          {t('builder.forms.education.addSchool')}
        </Button>
      )}
    </div>
  );
};
