using System.Windows;
using System.Windows.Media;
using System.Windows.Controls;

namespace SmartDoc.App;

/// <summary>Hộp nhập một dòng, dùng cho đổi tên lô.</summary>
public static class TextPrompt
{
    public static string? Show(Window owner, string title, string value)
    {
        var box = new TextBox { Text = value, Margin = new Thickness(0, 0, 0, 12), MinWidth = 300 };
        var ok = new Button { Content = "Lưu", IsDefault = true, Padding = new Thickness(14, 4, 14, 4) };
        var cancel = new Button { Content = "Hủy", IsCancel = true, Padding = new Thickness(14, 4, 14, 4), Margin = new Thickness(0, 0, 8, 0) };
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        buttons.Children.Add(cancel);
        buttons.Children.Add(ok);
        var panel = new StackPanel { Margin = new Thickness(16) };
        panel.Children.Add(box);
        panel.Children.Add(buttons);
        var window = new Window
        {
            Title = title, Content = panel, Owner = owner, SizeToContent = SizeToContent.WidthAndHeight, Background = Brushes.White,
            FontFamily = new FontFamily("Segoe UI Variable Text, Segoe UI"), FontSize = 13, UseLayoutRounding = true,
            ResizeMode = ResizeMode.NoResize, WindowStartupLocation = WindowStartupLocation.CenterOwner,
        };
        ok.Click += (_, _) => window.DialogResult = true;
        box.Loaded += (_, _) => { box.Focus(); box.SelectAll(); };
        return window.ShowDialog() == true ? box.Text : null;
    }
}
